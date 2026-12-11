"""The worker on Postgres: the real checkpointer and the advisory lock, with stub plugins and an in-memory store."""

from types import SimpleNamespace

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import RetryPolicy
from sqlalchemy import create_engine

from gameplay_core.models import FaultMode, JobSpec, JobStatus, Video
from gameplay_core.registry import Registry
from gameplay_core.testing import FakeObjectStore
from gameplay_db import Database, psycopg_url
from gameplay_db.testing import integration_database_url, temporary_database
from gameplay_media.testing import make_clip
from gameplay_worker.worker import Worker

pytestmark = pytest.mark.integration


def test_a_job_fails_is_retried_and_rerun_on_the_postgres_checkpointer(tmp_path):
    with (
        temporary_database(integration_database_url()) as url,
        PostgresSaver.from_conn_string(psycopg_url(url)) as saver,
    ):
        saver.setup()
        engine = create_engine(url)
        db, objects = Database(engine), FakeObjectStore()
        objects.put_file("videos/v1/source.mp4", make_clip(tmp_path / "clip.mp4"))
        db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="clip.mp4"))
        settings = SimpleNamespace(work_dir=tmp_path / "work", plugin_for=lambda slot: "stub")
        worker = Worker(settings, db, objects, Registry(), saver, retry=RetryPolicy(initial_interval=0, jitter=False))
        job_id = db.add_job(
            JobSpec(video_id="v1", plugins={"ingest": "pyav"}, fail_steps={"proof_check": FaultMode.always})
        )
        with engine.connect() as lock_conn:
            worker.run_once(lock_conn)
            assert db.job(job_id).status == JobStatus.failed
            db.request_retry(job_id, fail_steps={})
            worker.run_once(lock_conn)
            assert db.job(job_id).status == JobStatus.succeeded
            db.request_rerun(job_id, "preprocessing")
            worker.run_once(lock_conn)
        steps = db.job(job_id).steps
        assert db.job(job_id).status == JobStatus.succeeded
        assert [sum(r.slot == "ingest" for r in steps), sum(r.slot == "proof_check" for r in steps)] == [2, 5]
        engine.dispose()
