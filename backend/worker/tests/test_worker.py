from types import SimpleNamespace

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import RetryPolicy
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from gameplay_core.models import FaultMode, JobSpec, JobStatus, Video
from gameplay_core.registry import Registry
from gameplay_core.steps import SLOTS, BudgetExceeded
from gameplay_core.testing import FakeObjectStore
from gameplay_db import Database
from gameplay_db.tables import Base
from gameplay_media.testing import make_clip
from gameplay_worker.worker import Worker

FAST = RetryPolicy(initial_interval=0, jitter=False)


def setup(tmp_path, registry=None, **spec):
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    db, objects = Database(engine), FakeObjectStore()
    objects.put_file("videos/v1/clip.mp4", make_clip(tmp_path / "clip.mp4"))
    db.add_video(Video(id="v1", storage_key="videos/v1/clip.mp4", filename="clip.mp4"))
    settings = SimpleNamespace(work_dir=tmp_path / "work", plugin_for=lambda slot: "stub")
    worker = Worker(settings, db, objects, registry or Registry(), InMemorySaver(), retry=FAST)
    return worker, db, db.add_job(JobSpec(video_id="v1", **{"plugins": {"ingest": "pyav"}, **spec}))


def attempts(db, job_id):
    return [sum(r.slot == s for r in db.job(job_id).steps) for s in SLOTS]


def test_the_worker_registers_its_plugins_and_runs_a_queued_job_to_the_end(tmp_path):
    worker, db, job_id = setup(tmp_path)
    assert db.plugins()["ingest"] == ["pyav", "stub"]
    assert worker.run_once() is True
    job = db.job(job_id)
    assert job.status == JobStatus.succeeded and job.worker_id == worker.id
    assert db.video("v1").frame_count == 30  # probed by ingest.pyav from the downloaded copy
    assert len(db.findings(job_id)) == 5 and all(f.check for f in db.findings(job_id))
    assert not (tmp_path / "work" / "jobs" / job_id).exists()  # the local copy is deleted after the job
    assert worker.run_once() is False  # nothing left to claim


def test_a_failed_job_is_retried_from_the_failed_step_after_the_fault_is_cleared(tmp_path):
    worker, db, job_id = setup(tmp_path, fail_steps={"analysis": FaultMode.always})
    worker.run_once()
    job = db.job(job_id)
    assert job.status == JobStatus.failed and "InjectedFailure" in job.error
    assert attempts(db, job_id) == [1, 1, 1, 1, 1, 1, 3, 0]
    db.request_retry(job_id, fail_steps={})  # the analyst retries without the fault
    worker.run_once()
    assert db.job(job_id).status == JobStatus.succeeded
    assert attempts(db, job_id) == [1, 1, 1, 1, 1, 1, 4, 1]


def test_a_rerun_runs_the_stage_and_later_stages_again(tmp_path):
    worker, db, job_id = setup(tmp_path)
    worker.run_once()
    db.request_rerun(job_id, "analysis")
    worker.run_once()
    job = db.job(job_id)
    assert (job.status, job.rerun_from) == (JobStatus.succeeded, None)
    assert attempts(db, job_id) == [1, 1, 1, 1, 1, 1, 2, 2]


class BrokeAnalysis:
    slot, name, version = "analysis", "broke", "1"

    def run(self, ctx, inputs):
        raise BudgetExceeded("spent $20.10 of $20.00")


class WithBroke(Registry):
    def get(self, slot, name):
        return BrokeAnalysis() if (slot, name) == ("analysis", "broke") else super().get(slot, name)


def test_a_job_whose_agent_passes_its_budget_ends_with_status_budget(tmp_path):
    worker, db, job_id = setup(tmp_path, WithBroke(), plugins={"ingest": "pyav", "analysis": "broke"})
    worker.run_once()
    job = db.job(job_id)
    assert job.status == JobStatus.budget and "spent $20.10" in job.error
