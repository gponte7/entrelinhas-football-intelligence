from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
)
from sqlalchemy.schema import Identity

from app.db.schema import metadata


EXPECTED_TABLES = {
    "data_sources",
    "data_ingestion_runs",
    "external_ids",
    "competitions",
    "seasons",
    "teams",
    "players",
    "matches",
    "lineups",
    "events",
    "player_match_stats",
    "team_match_stats",
    "player_metrics",
    "model_runs",
}

PROVENANCE_TABLES = {
    "competitions",
    "seasons",
    "teams",
    "players",
    "matches",
    "lineups",
    "events",
    "player_match_stats",
    "team_match_stats",
}


def test_schema_has_exactly_the_approved_tables_and_identity_keys() -> None:
    assert set(metadata.tables) == EXPECTED_TABLES

    for table in metadata.tables.values():
        identity = table.c.id.identity
        assert isinstance(identity, Identity)
        assert identity.always is True
        assert table.primary_key.columns.keys() == ["id"]


def test_foreign_keys_are_explicitly_non_cascading() -> None:
    for table in metadata.tables.values():
        for constraint in table.constraints:
            if isinstance(constraint, ForeignKeyConstraint):
                assert constraint.ondelete == "NO ACTION"
                assert constraint.onupdate == "NO ACTION"


def test_provenance_uses_source_and_run_as_a_composite_key() -> None:
    for table_name in PROVENANCE_TABLES:
        table = metadata.tables[table_name]
        assert {"source_id", "ingestion_run_id"} <= set(table.c.keys())
        foreign_keys = [
            constraint
            for constraint in table.constraints
            if isinstance(constraint, ForeignKeyConstraint)
        ]
        assert any(
            [column.name for column in constraint.columns]
            == ["source_id", "ingestion_run_id"]
            and [element.target_fullname for element in constraint.elements]
            == ["data_ingestion_runs.source_id", "data_ingestion_runs.id"]
            for constraint in foreign_keys
        )


def test_relational_and_partial_unique_constraints_are_present() -> None:
    runs = metadata.tables["data_ingestion_runs"]
    seasons = metadata.tables["seasons"]
    matches = metadata.tables["matches"]
    external_ids = metadata.tables["external_ids"]

    assert any(
        isinstance(constraint, UniqueConstraint)
        and constraint.columns.keys() == ["source_id", "id"]
        for constraint in runs.constraints
    )
    assert any(
        isinstance(constraint, UniqueConstraint)
        and constraint.columns.keys() == ["competition_id", "id"]
        for constraint in seasons.constraints
    )
    assert matches.c.season_id.nullable is False
    assert any(
        isinstance(constraint, ForeignKeyConstraint)
        and [column.name for column in constraint.columns]
        == ["competition_id", "season_id"]
        for constraint in matches.constraints
    )
    assert any(
        isinstance(constraint, CheckConstraint)
        and "entity_type" in str(constraint.sqltext)
        and "competition_id" in str(constraint.sqltext)
        and "match_id" in str(constraint.sqltext)
        for constraint in external_ids.constraints
    )

    metric_indexes = metadata.tables["player_metrics"].indexes
    assert {
        index.name
        for index in metric_indexes
        if index.unique
        and index.dialect_options["postgresql"].get("where") is not None
    } == {
        "player_metrics_model_run_unique_idx",
        "player_metrics_no_model_unique_idx",
    }


def test_statistics_are_unique_per_match_and_entity() -> None:
    for table_name, entity_column in (
        ("player_match_stats", "player_id"),
        ("team_match_stats", "team_id"),
    ):
        table = metadata.tables[table_name]
        assert any(
            isinstance(constraint, UniqueConstraint)
            and constraint.columns.keys() == ["match_id", entity_column]
            for constraint in table.constraints
        )


def test_statsbomb_catalog_columns_and_constraints_are_in_metadata() -> None:
    sources = metadata.tables["data_sources"]
    competitions = metadata.tables["competitions"]
    runs = metadata.tables["data_ingestion_runs"]

    assert isinstance(sources.c.source_key.type, Text)
    assert sources.c.source_key.nullable is False
    assert any(
        isinstance(constraint, UniqueConstraint)
        and constraint.columns.keys() == ["source_key"]
        and constraint.name == "uq_data_sources_source_key"
        for constraint in sources.constraints
    )

    for column_name in ("competition_youth", "competition_international"):
        column = competitions.c[column_name]
        assert isinstance(column.type, Boolean)
        assert column.nullable is True
        assert column.default is None
        assert column.server_default is None

    for column_name in (
        "records_inserted",
        "records_updated",
        "records_rejected",
    ):
        column = runs.c[column_name]
        assert isinstance(column.type, BigInteger)
        assert column.nullable is False
        assert str(column.server_default.arg) == "0"

    assert any(
        isinstance(constraint, CheckConstraint)
        and constraint.name == "ck_data_ingestion_runs_nonnegative_operation_counts"
        and all(
            f"{column_name} >= 0" in str(constraint.sqltext)
            for column_name in (
                "records_inserted",
                "records_updated",
                "records_rejected",
            )
        )
        for constraint in runs.constraints
    )
