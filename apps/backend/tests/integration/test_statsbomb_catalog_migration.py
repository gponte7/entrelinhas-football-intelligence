import pytest
from alembic import command
from sqlalchemy import BigInteger, Boolean, Text, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError


PREVIOUS_REVISION = "0007_canonical_check_names"


def _insert_source(connection, name: str, provider: str, source_key: str) -> int:
    return connection.execute(
        text(
            "INSERT INTO data_sources (name, provider, source_key) "
            "VALUES (:name, :provider, :source_key) RETURNING id"
        ),
        {"name": name, "provider": provider, "source_key": source_key},
    ).scalar_one()


def test_catalog_schema_types_defaults_and_database_constraints(
    migrated_connection,
) -> None:
    connection, _, schema_name = migrated_connection
    inspector = inspect(connection)

    source_columns = {
        column["name"]: column
        for column in inspector.get_columns("data_sources", schema=schema_name)
    }
    assert isinstance(source_columns["source_key"]["type"], Text)
    assert source_columns["source_key"]["nullable"] is False
    assert any(
        constraint["name"] == "uq_data_sources_source_key"
        and constraint["column_names"] == ["source_key"]
        for constraint in inspector.get_unique_constraints(
            "data_sources", schema=schema_name
        )
    )

    competition_columns = {
        column["name"]: column
        for column in inspector.get_columns("competitions", schema=schema_name)
    }
    for column_name in ("competition_youth", "competition_international"):
        assert isinstance(competition_columns[column_name]["type"], Boolean)
        assert competition_columns[column_name]["nullable"] is True
        assert competition_columns[column_name]["default"] is None

    run_columns = {
        column["name"]: column
        for column in inspector.get_columns(
            "data_ingestion_runs", schema=schema_name
        )
    }
    counter_names = (
        "records_inserted",
        "records_updated",
        "records_rejected",
    )
    for column_name in counter_names:
        assert isinstance(run_columns[column_name]["type"], BigInteger)
        assert run_columns[column_name]["nullable"] is False
        assert run_columns[column_name]["default"] == "0"

    check_constraints = {
        constraint["name"]: constraint["sqltext"]
        for constraint in inspector.get_check_constraints(
            "data_ingestion_runs", schema=schema_name
        )
    }
    new_check = check_constraints[
        "ck_data_ingestion_runs_nonnegative_operation_counts"
    ]
    assert all(f"{column_name} >= 0" in new_check for column_name in counter_names)
    assert "ck_data_ingestion_runs_status_values" in check_constraints
    assert "ck_data_ingestion_runs_nonnegative_counts" in check_constraints

    source_id = _insert_source(
        connection,
        "Test source",
        "Test provider",
        "test.schema-source",
    )
    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            _insert_source(
                connection,
                "Duplicate key source",
                "Test provider",
                "test.schema-source",
            )

    run = connection.execute(
        text(
            "INSERT INTO data_ingestion_runs "
            "(source_id, status, started_at, records_written) "
            "VALUES (:source_id, 'running', now(), 7) "
            "RETURNING records_read, records_written, records_inserted, "
            "records_updated, records_rejected"
        ),
        {"source_id": source_id},
    ).mappings().one()
    assert dict(run) == {
        "records_read": 0,
        "records_written": 7,
        "records_inserted": 0,
        "records_updated": 0,
        "records_rejected": 0,
    }

    for column_name in counter_names:
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                connection.execute(
                    text(
                        f"UPDATE data_ingestion_runs SET {column_name} = -1 "
                        "WHERE source_id = :source_id"
                    ),
                    {"source_id": source_id},
                )


def test_upgrade_backfills_only_the_explicit_statsbomb_source(
    migrated_connection,
) -> None:
    connection, config, _ = migrated_connection
    command.downgrade(config, PREVIOUS_REVISION)

    source_id = connection.execute(
        text(
            "INSERT INTO data_sources (name, provider) "
            "VALUES ('StatsBomb Open Data', 'StatsBomb') RETURNING id"
        )
    ).scalar_one()

    command.upgrade(config, "head")

    assert (
        connection.execute(
            text("SELECT source_key FROM data_sources WHERE id = :source_id"),
            {"source_id": source_id},
        ).scalar_one()
        == "statsbomb.open-data"
    )


def test_upgrade_fails_for_unmapped_legacy_sources(migrated_connection) -> None:
    connection, config, _ = migrated_connection
    command.downgrade(config, PREVIOUS_REVISION)
    source_id = connection.execute(
        text(
            "INSERT INTO data_sources (name, provider) "
            "VALUES ('Unrecognized source', 'Other provider') RETURNING id"
        )
    ).scalar_one()

    with pytest.raises(DBAPIError, match="no approved mapping") as error:
        command.upgrade(config, "head")

    assert str(source_id) in str(error.value)


def test_upgrade_fails_instead_of_merging_duplicate_statsbomb_sources(
    migrated_connection,
) -> None:
    connection, config, _ = migrated_connection
    command.downgrade(config, PREVIOUS_REVISION)
    source_ids = [
        connection.execute(
            text(
                "INSERT INTO data_sources (name, provider) "
                "VALUES ('StatsBomb Open Data', 'StatsBomb') RETURNING id"
            )
        ).scalar_one()
        for _ in range(2)
    ]

    with pytest.raises(DBAPIError, match="multiple legacy rows match") as error:
        command.upgrade(config, "head")

    assert all(str(source_id) in str(error.value) for source_id in source_ids)


def test_downgrade_removes_only_new_catalog_schema(migrated_connection) -> None:
    connection, config, schema_name = migrated_connection
    inspector = inspect(connection)
    tables_before = set(inspector.get_table_names(schema=schema_name))
    external_id_checks_before = {
        item["name"]
        for item in inspector.get_check_constraints(
            "external_ids", schema=schema_name
        )
    }

    command.downgrade(config, PREVIOUS_REVISION)

    inspector = inspect(connection)
    assert set(inspector.get_table_names(schema=schema_name)) == tables_before
    assert "source_key" not in {
        column["name"]
        for column in inspector.get_columns("data_sources", schema=schema_name)
    }
    assert not {
        "competition_youth",
        "competition_international",
    } & {
        column["name"]
        for column in inspector.get_columns("competitions", schema=schema_name)
    }
    assert not {
        "records_inserted",
        "records_updated",
        "records_rejected",
    } & {
        column["name"]
        for column in inspector.get_columns(
            "data_ingestion_runs", schema=schema_name
        )
    }
    assert {
        item["name"]
        for item in inspector.get_check_constraints(
            "external_ids", schema=schema_name
        )
    } == external_id_checks_before
    old_run_check_names = {
        item["name"]
        for item in inspector.get_check_constraints(
            "data_ingestion_runs", schema=schema_name
        )
    }
    assert {
        "ck_data_ingestion_runs_status_values",
        "ck_data_ingestion_runs_nonnegative_counts",
        "ck_data_ingestion_runs_valid_finished_at",
    } <= old_run_check_names

    command.upgrade(config, "head")

    inspector = inspect(connection)
    assert set(inspector.get_table_names(schema=schema_name)) == tables_before
    assert "source_key" in {
        column["name"]
        for column in inspector.get_columns("data_sources", schema=schema_name)
    }
    assert {
        item["name"]
        for item in inspector.get_check_constraints(
            "external_ids", schema=schema_name
        )
    } == external_id_checks_before
