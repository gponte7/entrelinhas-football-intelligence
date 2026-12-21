from unittest.mock import Mock

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.db import session as db_session
from app.db.engine import get_engine
from app.db.repositories import TableRepository
from app.db.schema import metadata
from app.db.session import get_db_session, get_session_factory


def _session_factory_for_test_connection(connection):
    return sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )


def test_engine_and_session_dependency_use_isolated_postgres(
    migrated_connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection, _, _ = migrated_connection
    engine = get_engine()
    assert connection.engine is engine
    assert engine.url.drivername == "postgresql+psycopg"
    assert engine.url.host in {"localhost", "127.0.0.1", "::1"}
    assert engine.url.database == "entrelinhas_test"
    assert connection.execute(text("SELECT current_database()")).scalar_one() == (
        "entrelinhas_test"
    )

    production_factory = get_session_factory()
    assert production_factory.kw["bind"] is engine
    production_session = production_factory()
    try:
        assert production_session.execute(
            text("SELECT current_database()")
        ).scalar_one() == "entrelinhas_test"
    finally:
        production_session.close()

    factory = _session_factory_for_test_connection(connection)
    created_sessions = []

    def create_session():
        session = factory()
        session.close = Mock(wraps=session.close)
        created_sessions.append(session)
        return session

    with monkeypatch.context() as patch:
        patch.setattr(
            db_session,
            "get_session_factory",
            lambda: create_session,
        )
        dependency = get_db_session()
        session = next(dependency)
        assert session.execute(text("SELECT 1")).scalar_one() == 1
        assert session.in_transaction()

        dependency.close()

        assert not session.in_transaction()
        session.close.assert_called_once_with()
        assert created_sessions == [session]


def test_table_repository_inserts_and_finds_record_by_id(
    migrated_connection,
) -> None:
    connection, _, _ = migrated_connection
    session = _session_factory_for_test_connection(connection)()
    repository = TableRepository(session, metadata.tables["data_sources"])

    try:
        with session.begin():
            inserted = repository.add(
                {
                    "name": "integration-source",
                    "source_key": "test.integration-source",
                }
            )
            found = repository.get_by_id(inserted["id"])
            assert found is not None
            assert found["id"] == inserted["id"]
            assert found["name"] == "integration-source"
    finally:
        session.close()


def test_session_rollback_and_dependency_close_do_not_commit(
    migrated_connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection, _, _ = migrated_connection
    factory = _session_factory_for_test_connection(connection)
    table = metadata.tables["data_sources"]
    repository_session = factory()
    try:
        transaction = repository_session.begin()
        TableRepository(repository_session, table).add(
            {
                "name": "explicit-rollback",
                "source_key": "test.explicit-rollback",
            }
        )
        transaction.rollback()
        assert connection.execute(
            text("SELECT count(*) FROM data_sources WHERE name = :name"),
            {"name": "explicit-rollback"},
        ).scalar_one() == 0
    finally:
        repository_session.close()

    with monkeypatch.context() as patch:
        patch.setattr(db_session, "get_session_factory", lambda: factory)
        dependency = get_db_session()
        session = next(dependency)
        repository = TableRepository(session, table)
        pending = repository.add(
            {
                "name": "dependency-close",
                "source_key": "test.dependency-close",
            }
        )
        assert pending["id"] is not None
        assert connection.execute(
            text("SELECT count(*) FROM data_sources WHERE name = :name"),
            {"name": "dependency-close"},
        ).scalar_one() == 1

        dependency.close()

    assert connection.execute(
        text("SELECT count(*) FROM data_sources WHERE name = :name"),
        {"name": "dependency-close"},
    ).scalar_one() == 0
