import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from gameplay_db import Database
from gameplay_db.tables import Base


@pytest.fixture
def db():
    """Unit tests run on in-memory SQLite: no queue locks there, which the integration tests cover on Postgres."""
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return Database(engine)
