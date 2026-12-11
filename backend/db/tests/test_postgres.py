import os
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text

from gameplay_core.models import JobSpec, JobStatus, Video
from gameplay_db import Database
from gameplay_db.objects import S3ObjectStore
from gameplay_db.tables import Base
from gameplay_db.testing import integration_database_url, temporary_database

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine():
    with temporary_database(integration_database_url()) as url:
        engine = create_engine(url)
        yield engine
        engine.dispose()


@pytest.fixture
def db(engine):
    with engine.begin() as c:
        c.execute(text("TRUNCATE videos, jobs, plugins CASCADE"))
    db = Database(engine)
    db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4"))
    return db


def test_the_migrations_match_the_models(engine):
    with engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}), Base.metadata) == []


def test_a_job_locked_by_one_worker_is_skipped_by_the_next(db, engine):
    first, second = db.add_job(JobSpec(video_id="v1")), db.add_job(JobSpec(video_id="v1"))
    with engine.connect() as other:
        other.execute(text("SELECT id FROM jobs WHERE id = :id FOR UPDATE"), {"id": first})  # mid-claim
        assert db.claim("worker-b").id == second
        other.rollback()
    assert db.claim("worker-a").id == first


def test_a_job_whose_worker_died_is_queued_again(db, engine):
    job_id = db.add_job(JobSpec(video_id="v1"))
    lock_conn = engine.connect()
    assert db.claim("worker-a", lock_conn).id == job_id
    assert db.requeue_orphans() == []  # its worker holds the lock
    lock_conn.invalidate()  # the worker dies: its connection closes and the lock goes with it
    assert db.requeue_orphans() == [job_id]
    assert db.job(job_id).status == JobStatus.queued


def test_a_finished_job_releases_its_lock(db, engine):
    job_id = db.add_job(JobSpec(video_id="v1"))
    with engine.connect() as lock_conn:
        db.claim("worker-a", lock_conn)
        db.finish(job_id, JobStatus.succeeded)
        db.release(lock_conn, job_id)
        with engine.connect() as other:
            assert other.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:id, 0))"), {"id": job_id}).scalar()


def test_the_s3_store_round_trips_files_and_bytes(tmp_path):
    store = S3ObjectStore(
        f"ga-test-{uuid4().hex[:12]}",
        os.environ.get("GA_S3_ENDPOINT_URL"),
        os.environ.get("GA_S3_ACCESS_KEY"),
        os.environ.get("GA_S3_SECRET_KEY"),
    )
    store.client.create_bucket(Bucket=store.bucket)
    try:
        src = tmp_path / "a.bin"
        src.write_bytes(b"video")
        store.put_file("videos/x/source.mp4", src)
        store.put_bytes("frames/x/1.000_thumb.jpg", b"jpeg", "image/jpeg")
        assert store.exists("videos/x/source.mp4") and not store.exists("videos/y/source.mp4")
        store.get_file("videos/x/source.mp4", tmp_path / "copy" / "source.mp4")
        assert (tmp_path / "copy" / "source.mp4").read_bytes() == b"video"
        assert store.get_bytes("frames/x/1.000_thumb.jpg") == b"jpeg"
        store.delete_prefix("videos/x/")  # deleting a recording
        assert not store.exists("videos/x/source.mp4") and store.exists("frames/x/1.000_thumb.jpg")
    finally:
        for o in store.client.list_objects_v2(Bucket=store.bucket).get("Contents", []):
            store.client.delete_object(Bucket=store.bucket, Key=o["Key"])
        store.client.delete_bucket(Bucket=store.bucket)


def test_setup_lets_the_frontend_upload_to_the_bucket_from_its_own_address():
    """The browser PUTs uploads straight to the bucket on another origin, so the bucket allows the frontend's."""
    store = S3ObjectStore(
        f"ga-test-{uuid4().hex[:12]}",
        os.environ.get("GA_S3_ENDPOINT_URL"),
        os.environ.get("GA_S3_ACCESS_KEY"),
        os.environ.get("GA_S3_SECRET_KEY"),
    )
    try:
        store.ensure_bucket(cors_origins=["http://ui.test"], cors_max_age_seconds=3600)
        store.ensure_bucket(cors_origins=["http://ui.test"], cors_max_age_seconds=3600)  # setup runs on every deploy
        [rule] = store.client.get_bucket_cors(Bucket=store.bucket)["CORSRules"]
        assert (rule["AllowedOrigins"], rule["AllowedMethods"]) == (["http://ui.test"], ["PUT"])
        assert rule["MaxAgeSeconds"] == 3600  # Railway's bucket (Tigris) rejects a rule without it
    finally:
        store.client.delete_bucket(Bucket=store.bucket)
