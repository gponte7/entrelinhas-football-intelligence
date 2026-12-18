import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


def get_database_url() -> URL:
    load_dotenv(REPOSITORY_ROOT / ".env")
    raw_url = os.environ.get("DATABASE_URL")
    if not raw_url:
        raise RuntimeError("DATABASE_URL must be set to access PostgreSQL.")

    try:
        url = make_url(raw_url)
    except ArgumentError as exc:
        raise RuntimeError("DATABASE_URL must be a valid PostgreSQL URL.") from exc

    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("DATABASE_URL must use PostgreSQL with the psycopg driver.")

    return url
