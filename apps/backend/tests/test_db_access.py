import asyncio
from collections.abc import Iterator
from unittest.mock import Mock

import httpx
import pytest
from sqlalchemy.dialects import postgresql

from app.main import app
from app.db import config as db_config
from app.db.engine import create_database_engine
from app.db.repositories import TableRepository
from app.db.schema import metadata
from app.db.session import get_db_session


def test_database_url_loads_root_env_and_uses_psycopg(monkeypatch) -> None:
    calls: list[tuple[object, bool]] = []
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://test_user:test_password@127.0.0.1:5432/entrelinhas_test",
    )

    def record_load_dotenv(path: object, override: bool = False) -> bool:
        calls.append((path, override))
        return False

    monkeypatch.setattr(db_config, "load_dotenv", record_load_dotenv)

    url = db_config.get_database_url()

    assert url.drivername == "postgresql+psycopg"
    assert calls == [(db_config.REPOSITORY_ROOT / ".env", False)]


def test_database_url_rejects_non_postgresql_driver_without_echoing_url(
    monkeypatch,
) -> None:
    secret_url = "sqlite:///private-test.db"
    monkeypatch.setenv("DATABASE_URL", secret_url)
    monkeypatch.setattr(db_config, "load_dotenv", lambda *_args, **_kwargs: False)

    with pytest.raises(RuntimeError) as exc_info:
        db_config.get_database_url()

    assert secret_url not in str(exc_info.value)


def test_database_url_missing_error_does_not_include_credentials(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db_config, "load_dotenv", lambda *_args, **_kwargs: False)

    with pytest.raises(RuntimeError, match="DATABASE_URL must be set"):
        db_config.get_database_url()


def test_database_engine_uses_a_bounded_pre_ping_pool() -> None:
    engine = create_database_engine(
        "postgresql+psycopg://test_user:test_password@127.0.0.1:5432/entrelinhas_test"
    )
    try:
        assert engine.dialect.name == "postgresql"
        assert engine.pool.size() == 5
        assert engine.pool._max_overflow == 5
        assert engine.pool._pre_ping is True
        assert engine.hide_parameters is True
    finally:
        engine.dispose()


def test_database_session_dependency_closes_session(monkeypatch) -> None:
    session = Mock()
    monkeypatch.setattr(
        "app.db.session.get_session_factory",
        lambda: lambda: session,
    )

    dependency: Iterator[object] = get_db_session()
    assert next(dependency) is session

    with pytest.raises(StopIteration):
        next(dependency)

    session.close.assert_called_once_with()


def test_health_endpoint_does_not_require_database_configuration(
    monkeypatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    async def request_health() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get("/health")

    response = asyncio.run(request_health())
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_table_repository_uses_existing_metadata_and_does_not_commit() -> None:
    session = Mock()
    returned_row = {"id": 42, "name": "source"}
    session.execute.return_value.mappings.return_value.one_or_none.return_value = (
        returned_row
    )
    table = metadata.tables["data_sources"]

    row = TableRepository(session, table).get_by_id(42)

    statement = session.execute.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert row is returned_row
    assert table in statement.get_final_froms()
    assert 42 in compiled.params.values()
    session.commit.assert_not_called()


def test_table_repository_add_returns_inserted_row_without_committing() -> None:
    session = Mock()
    returned_row = {"id": 42, "source_key": "test.source", "name": "source"}
    session.execute.return_value.mappings.return_value.one.return_value = returned_row
    table = metadata.tables["data_sources"]

    row = TableRepository(session, table).add(
        {"source_key": "test.source", "name": "source"}
    )

    statement = session.execute.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert row is returned_row
    assert statement.table is table
    assert "RETURNING" in compiled.string
    assert "source" in compiled.params.values()
    session.commit.assert_not_called()
