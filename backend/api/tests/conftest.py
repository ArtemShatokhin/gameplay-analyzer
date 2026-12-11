from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from gameplay_api.app import Services, create_app
from gameplay_core.testing import FakeObjectStore
from gameplay_db import Database
from gameplay_db.tables import Base


@pytest.fixture
def services(tmp_path):
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    db = Database(engine)
    db.register_plugins({"ingest": ["pyav", "stub"], "first_pass": ["stub"]})
    settings = SimpleNamespace(
        work_dir=tmp_path / "work", plugin_for=lambda slot: "stub", playback_link_seconds=3600, upload_link_seconds=3600
    )
    return Services(db=db, objects=FakeObjectStore(), settings=settings)


@pytest.fixture
def client(services):
    return TestClient(create_app(services))
