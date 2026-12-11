"""`python -m gameplay_worker`: the worker process. `python -m gameplay_worker setup` creates LangGraph's checkpoint
tables and the S3 bucket (the compose `migrate` service runs it after `alembic upgrade head`)."""

import logging
import signal
import sys
from typing import Any, cast

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from gameplay_core.registry import Registry
from gameplay_core.settings import Settings
from gameplay_db import Database, make_engine, psycopg_url
from gameplay_db.objects import S3ObjectStore
from gameplay_worker.worker import Worker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    if sys.argv[1:] == ["setup"]:
        with PostgresSaver.from_conn_string(psycopg_url(settings.database_url)) as saver:
            saver.setup()
        # The browser may reuse the bucket's answer to its pre-upload check for as long as an upload link is valid.
        S3ObjectStore.from_settings(settings).ensure_bucket(settings.s3_cors_origins, settings.upload_link_seconds)
        return
    engine = make_engine(settings.database_url)
    # The checkpointer's connection settings follow LangGraph's docs for a pool (autocommit, dict rows).
    with ConnectionPool(
        psycopg_url(settings.database_url), kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    ) as pool:
        worker = Worker(
            settings,
            Database(engine),
            S3ObjectStore.from_settings(settings),
            Registry(),
            PostgresSaver(cast(Any, pool)),  # dict rows are set in kwargs; the pool's type misses that
        )
        signal.signal(signal.SIGTERM, lambda *_: worker.stop())
        signal.signal(signal.SIGINT, lambda *_: worker.stop())
        with engine.connect() as lock_conn:  # holds the running job's advisory lock
            worker.run_forever(lock_conn, settings.worker_poll_seconds)


if __name__ == "__main__":
    main()
