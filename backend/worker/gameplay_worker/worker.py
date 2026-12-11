"""Claims queued jobs one at a time and runs each through the job graph. Status lives in the database: the step
wrapper writes step runs, and the worker sets only the job's final status."""

import logging
import os
import shutil
import socket
import threading
from pathlib import Path
from typing import Any

from langgraph.types import RetryPolicy
from sqlalchemy import Connection

from gameplay_core.models import Job, JobStatus, Video
from gameplay_core.protocols import ObjectStore
from gameplay_core.registry import Registry
from gameplay_core.steps import BudgetExceeded
from gameplay_db import Database
from gameplay_pipeline import Deps, Runner

log = logging.getLogger("gameplay_worker")


class Worker:
    def __init__(
        self,
        settings: Any,
        db: Database,
        objects: ObjectStore,
        registry: Registry,
        checkpointer: Any,
        retry: RetryPolicy | None = None,
    ):
        self.id = f"{socket.gethostname()}-{os.getpid()}"
        self.settings, self.db, self.objects = settings, db, objects
        self.job: Job | None = None  # the job running now; one per worker process
        self.stopping = threading.Event()
        deps = Deps(registry=registry, store=db, objects=objects, settings=settings, video_path=self.video_path)
        if retry is not None:
            deps.retry = retry
        self.runner = Runner(deps, checkpointer)
        db.register_plugins(registry.plugins())

    def job_dir(self, job_id: str) -> Path:
        return Path(self.settings.work_dir) / "jobs" / job_id

    def video_path(self, video: Video) -> Path:
        """The local copy of the job's video, downloaded once per job (recordings reach 1.46 GB)."""
        assert self.job is not None, "video_path is only called while a job runs"
        path = self.job_dir(self.job.id) / Path(video.storage_key).name  # never the uploaded name: user input
        if not path.exists():
            self.objects.get_file(video.storage_key, path)
        return path

    def run_once(self, lock_conn: Connection | None = None) -> bool:
        """Claims and runs one job; False when none was queued. With a Postgres connection, the job's advisory lock
        is held on it while the job runs, and jobs whose worker died are put back in the queue first."""
        if lock_conn is not None:
            for job_id in self.db.requeue_orphans():
                log.warning("job %s lost its worker; queued again", job_id)
        job = self.db.claim(self.id, lock_conn)
        if job is None:
            return False
        try:
            self.execute(job)
        finally:
            if lock_conn is not None:
                self.db.release(lock_conn, job.id)
        return True

    def execute(self, job: Job) -> None:
        video = self.db.video(job.video_id)
        if video is None:
            self.db.finish(job.id, JobStatus.failed, f"video {job.video_id} does not exist")
            return
        self.job = job
        log.info("job %s: %s", job.id, f"rerun from {job.rerun_from}" if job.rerun_from else "run")
        status, error = JobStatus.succeeded, None
        try:
            self.runner.run(job.id, video, job.rerun_from)
        except BudgetExceeded as e:  # an agent passed its spending limit; what it found is saved
            status, error = JobStatus.budget, f"{type(e).__name__}: {e}"
            log.warning("job %s stopped on its budget: %s", job.id, error)
        except Exception as e:  # the step wrapper already recorded the failing step
            status, error = JobStatus.failed, f"{type(e).__name__}: {e}"
            log.warning("job %s failed: %s", job.id, error)
        finally:
            self.job = None
            shutil.rmtree(self.job_dir(job.id), ignore_errors=True)
        self.db.finish(job.id, status, error)
        log.info("job %s: %s", job.id, status)

    def run_forever(self, lock_conn: Connection | None, poll_seconds: float) -> None:
        """Runs jobs until stop() is called. Stopping does not interrupt a job: a hard kill loses at most the node
        that was running, since a checkpoint follows every node, and the job is queued again by another worker."""
        while not self.stopping.is_set():
            if not self.run_once(lock_conn):
                self.stopping.wait(poll_seconds)

    def stop(self) -> None:
        self.stopping.set()
