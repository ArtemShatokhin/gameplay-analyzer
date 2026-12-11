"""For integration tests: a throwaway Postgres database with the migrations applied, dropped afterwards, so tests
never touch data anyone would mind losing."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def integration_database_url() -> str:
    url = os.environ.get("GA_TEST_DATABASE_URL")
    if not url:
        raise RuntimeError("set GA_TEST_DATABASE_URL to the compose Postgres (see backend/db/AGENTS.md)")
    return url


@contextmanager
def temporary_database(url: str) -> Iterator[str]:
    """Creates a database next to the one `url` names, migrates it to head, yields its URL, then drops it."""
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    name = f"ga_test_{uuid4().hex[:12]}"
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    test_url = make_url(url).set(database=name).render_as_string(hide_password=False)
    try:
        cfg = Config(str(ALEMBIC_INI))
        cfg.attributes["url"] = test_url
        command.upgrade(cfg, "head")
        yield test_url
    finally:
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
