"""`uvicorn gameplay_api.main:app`: the API wired to Postgres and S3 from the GA_ settings."""

from typing import Any, cast

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from gameplay_api.access import AccessVerifier
from gameplay_api.app import Services, create_app, video_files
from gameplay_chat import Chat
from gameplay_core.settings import Settings
from gameplay_db import Database, make_engine, psycopg_url
from gameplay_db.objects import S3ObjectStore

settings = Settings()
db = Database(make_engine(settings.database_url))
objects = S3ObjectStore.from_settings(settings)
# The chat's checkpointer, set up like the worker's (LangGraph's docs for a pool: autocommit, dict rows). Its tables
# are created by the compose migrate service.
pool = ConnectionPool(
    psycopg_url(settings.database_url),
    kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    open=True,
)
checkpointer = PostgresSaver(cast(Any, pool))
chat = Chat(db, objects, settings, checkpointer, video_files(objects, settings))
access = AccessVerifier.from_settings(settings)
app = create_app(
    Services(db=db, objects=objects, settings=settings, chat=chat, access=access, checkpointer=checkpointer)
)
