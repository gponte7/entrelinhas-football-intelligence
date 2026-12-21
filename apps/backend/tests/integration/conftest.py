import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.pool import NullPool

from app.db.engine import get_engine
from app.db.session import dispose_database_connections


BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _validated_test_database_url() -> URL:
    raw_url = os.environ.get("TEST_DATABASE_URL")
    if not raw_url:
        pytest.fail(
            "Set TEST_DATABASE_URL to run PostgreSQL integration tests; "
            "they are required and will not be skipped."
        )

    try:
        url = make_url(raw_url)
    except ArgumentError:
        pytest.fail(
            "TEST_DATABASE_URL must match the isolated Docker Compose PostgreSQL "
            "test configuration."
        )
    expected_user = os.environ.get("TEST_POSTGRES_USER")
    expected_password = os.environ.get("TEST_POSTGRES_PASSWORD")
    raw_port = os.environ.get("TEST_POSTGRES_PORT")

    try:
        expected_port = int(raw_port) if raw_port is not None else None
    except ValueError:
        expected_port = None

    if (
        url.drivername != "postgresql+psycopg"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or url.database != "entrelinhas_test"
        or expected_port is None
        or url.port != expected_port
        or not expected_user
        or url.username != expected_user
        or not expected_password
        or url.password != expected_password
    ):
        pytest.fail(
            "PostgreSQL integration tests require the Compose test database "
            "configuration (loopback, entrelinhas_test, and matching process-only "
            "TEST_POSTGRES_* variables)."
        )

    return url


@pytest.fixture
def test_database_url() -> URL:
    return _validated_test_database_url()


@pytest.fixture
def migrated_connection(
    test_database_url: URL,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv(
        "DATABASE_URL",
        test_database_url.render_as_string(hide_password=False),
    )
    dispose_database_connections()
    engine = get_engine()
    connection = engine.connect()
    transaction = connection.begin()
    schema_name = f"migration_test_{uuid4().hex}"
    try:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema_name}"')
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema_name}"')
        config = Config(str(BACKEND_ROOT / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        yield connection, config, schema_name
    finally:
        transaction.rollback()
        connection.close()
        dispose_database_connections()


@pytest.fixture
def catalog_engine(test_database_url: URL) -> Iterator[Engine]:
    schema_name = f"catalog_test_{uuid4().hex}"
    bootstrap_engine = create_engine(test_database_url, poolclass=NullPool)
    scoped_engine: Engine | None = None
    schema_created = False

    try:
        with bootstrap_engine.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema_name}"')
        schema_created = True

        scoped_engine = create_engine(
            test_database_url,
            connect_args={"options": f"-csearch_path={schema_name}"},
            poolclass=NullPool,
        )
        with scoped_engine.connect() as connection:
            config = Config(str(BACKEND_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

        yield scoped_engine
    finally:
        if scoped_engine is not None:
            scoped_engine.dispose()
        if schema_created:
            with bootstrap_engine.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA "{schema_name}" CASCADE')
        bootstrap_engine.dispose()
