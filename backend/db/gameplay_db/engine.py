from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def psycopg_url(url: str) -> str:
    """The SQLAlchemy URL (postgresql+psycopg://...) as a plain libpq URL, for LangGraph's PostgresSaver."""
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)
