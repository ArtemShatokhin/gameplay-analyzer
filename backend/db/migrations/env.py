"""Alembic runs online only, against GA_DATABASE_URL. LangGraph's checkpoint tables are left out of autogenerate:
PostgresSaver.setup() owns them."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from gameplay_db.tables import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)

CHECKPOINT_TABLES = {"checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "table" and name in CHECKPOINT_TABLES)


url = config.attributes.get("url") or os.environ["GA_DATABASE_URL"]
with create_engine(url).connect() as connection:
    context.configure(
        connection=connection, target_metadata=Base.metadata, include_object=include_object, compare_type=True
    )
    with context.begin_transaction():
        context.run_migrations()
