from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL

from app.db.config import get_database_url


def create_database_engine(database_url: URL | str | None = None) -> Engine:
    url = get_database_url() if database_url is None else database_url
    return create_engine(
        url,
        echo=False,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=1800,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_database_engine()


def dispose_engine() -> None:
    if get_engine.cache_info().currsize:
        get_engine().dispose()
        get_engine.cache_clear()
