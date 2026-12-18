import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError


BACKEND_ROOT = Path(__file__).resolve().parents[2]
CHECK_CONSTRAINT_RENAMES = (
    (
        "data_ingestion_runs",
        "ck_data_ingestion_runs_ck_data_ingestion_runs_nonnegati_ef56",
        "ck_data_ingestion_runs_nonnegative_counts",
    ),
    (
        "data_ingestion_runs",
        "ck_data_ingestion_runs_ck_data_ingestion_runs_status_values",
        "ck_data_ingestion_runs_status_values",
    ),
    (
        "data_ingestion_runs",
        "ck_data_ingestion_runs_ck_data_ingestion_runs_valid_finished_at",
        "ck_data_ingestion_runs_valid_finished_at",
    ),
    (
        "events",
        "ck_events_ck_events_valid_event_time",
        "ck_events_valid_event_time",
    ),
    (
        "external_ids",
        "ck_external_ids_ck_external_ids_entity_type_target",
        "ck_external_ids_entity_type_target",
    ),
    (
        "external_ids",
        "ck_external_ids_ck_external_ids_entity_type_values",
        "ck_external_ids_entity_type_values",
    ),
    (
        "lineups",
        "ck_lineups_ck_lineups_nonnegative_jersey_minutes",
        "ck_lineups_nonnegative_jersey_minutes",
    ),
    (
        "matches",
        "ck_matches_ck_matches_different_teams",
        "ck_matches_different_teams",
    ),
    (
        "matches",
        "ck_matches_ck_matches_nonnegative_scores",
        "ck_matches_nonnegative_scores",
    ),
    (
        "matches",
        "ck_matches_ck_matches_status_values",
        "ck_matches_status_values",
    ),
    (
        "player_match_stats",
        "ck_player_match_stats_ck_player_match_stats_completed_p_c133",
        "ck_player_match_stats_completed_passes_lte_passes",
    ),
    (
        "player_match_stats",
        "ck_player_match_stats_ck_player_match_stats_nonnegative_counts",
        "ck_player_match_stats_nonnegative_counts",
    ),
    (
        "player_metrics",
        "ck_player_metrics_ck_player_metrics_nonnegative_minutes_basis",
        "ck_player_metrics_nonnegative_minutes_basis",
    ),
    (
        "seasons",
        "ck_seasons_ck_seasons_valid_date_range",
        "ck_seasons_valid_date_range",
    ),
    (
        "team_match_stats",
        "ck_team_match_stats_ck_team_match_stats_completed_passe_a43d",
        "ck_team_match_stats_completed_passes_lte_passes",
    ),
    (
        "team_match_stats",
        "ck_team_match_stats_ck_team_match_stats_nonnegative_counts",
        "ck_team_match_stats_nonnegative_counts",
    ),
)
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


def _check_constraint_definitions(connection, schema_name: str) -> dict:
    inspector = inspect(connection)
    return {
        (table_name, constraint["name"]): constraint["sqltext"]
        for table_name in EXPECTED_TABLES
        for constraint in inspector.get_check_constraints(
            table_name, schema=schema_name
        )
    }


def _test_database_url() -> str:
    raw_url = os.environ.get("TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests.")
    url = make_url(raw_url)
    if (
        url.drivername != "postgresql+psycopg"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").endswith("_test")
    ):
        pytest.fail(
            "TEST_DATABASE_URL must use psycopg, a loopback host, and a database "
            "name ending in _test."
        )
    return raw_url


@pytest.fixture
def migrated_connection():
    engine = create_engine(_test_database_url())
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
        engine.dispose()


def _insert_id(connection, statement: str, **parameters) -> int:
    return connection.execute(text(statement), parameters).scalar_one()


def _assert_integrity_error(connection, statement: str, **parameters) -> None:
    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(text(statement), parameters)


def test_migrations_upgrade_and_downgrade(migrated_connection) -> None:
    connection, config, schema_name = migrated_connection
    assert EXPECTED_TABLES <= set(inspect(connection).get_table_names(schema=schema_name))

    command.downgrade(config, "base")
    remaining = set(inspect(connection).get_table_names(schema=schema_name))
    assert not (EXPECTED_TABLES & remaining)


def test_check_constraint_names_migration_is_reversible(migrated_connection) -> None:
    connection, config, schema_name = migrated_connection
    expected_legacy_names = {
        (table_name, old_name)
        for table_name, old_name, _ in CHECK_CONSTRAINT_RENAMES
    }
    expected_canonical_names = {
        (table_name, new_name)
        for table_name, _, new_name in CHECK_CONSTRAINT_RENAMES
    }

    canonical_definitions = _check_constraint_definitions(connection, schema_name)
    assert set(canonical_definitions) == expected_canonical_names

    command.downgrade(config, "0006_api_query_indexes")
    legacy_definitions = _check_constraint_definitions(connection, schema_name)
    assert set(legacy_definitions) == expected_legacy_names
    for table_name, old_name, new_name in CHECK_CONSTRAINT_RENAMES:
        assert legacy_definitions[(table_name, old_name)] == canonical_definitions[
            (table_name, new_name)
        ]

    command.upgrade(config, "head")
    upgraded_definitions = _check_constraint_definitions(connection, schema_name)
    assert set(upgraded_definitions) == expected_canonical_names
    assert upgraded_definitions == canonical_definitions


def test_database_constraints_reject_invalid_relationships(migrated_connection) -> None:
    connection, _, _ = migrated_connection
    source_a = _insert_id(
        connection,
        "INSERT INTO data_sources (name) VALUES (:name) RETURNING id",
        name="constraint-test-a",
    )
    source_b = _insert_id(
        connection,
        "INSERT INTO data_sources (name) VALUES (:name) RETURNING id",
        name="constraint-test-b",
    )
    run_a = _insert_id(
        connection,
        "INSERT INTO data_ingestion_runs (source_id, status, started_at) "
        "VALUES (:source_id, 'running', now()) RETURNING id",
        source_id=source_a,
    )
    run_b = _insert_id(
        connection,
        "INSERT INTO data_ingestion_runs (source_id, status, started_at) "
        "VALUES (:source_id, 'running', now()) RETURNING id",
        source_id=source_b,
    )

    competition_a = _insert_id(
        connection,
        "INSERT INTO competitions (source_id, ingestion_run_id, name) "
        "VALUES (:source_id, :run_id, 'constraint-test-competition-a') RETURNING id",
        source_id=source_a,
        run_id=run_a,
    )
    competition_b = _insert_id(
        connection,
        "INSERT INTO competitions (source_id, ingestion_run_id, name) "
        "VALUES (:source_id, :run_id, 'constraint-test-competition-b') RETURNING id",
        source_id=source_b,
        run_id=run_b,
    )
    season_a = _insert_id(
        connection,
        "INSERT INTO seasons (source_id, ingestion_run_id, competition_id, label) "
        "VALUES (:source_id, :run_id, :competition_id, 'constraint-test-season-a') "
        "RETURNING id",
        source_id=source_a,
        run_id=run_a,
        competition_id=competition_a,
    )
    season_b = _insert_id(
        connection,
        "INSERT INTO seasons (source_id, ingestion_run_id, competition_id, label) "
        "VALUES (:source_id, :run_id, :competition_id, 'constraint-test-season-b') "
        "RETURNING id",
        source_id=source_b,
        run_id=run_b,
        competition_id=competition_b,
    )
    team_home = _insert_id(
        connection,
        "INSERT INTO teams (source_id, ingestion_run_id, name) "
        "VALUES (:source_id, :run_id, 'constraint-test-home') RETURNING id",
        source_id=source_a,
        run_id=run_a,
    )
    team_away = _insert_id(
        connection,
        "INSERT INTO teams (source_id, ingestion_run_id, name) "
        "VALUES (:source_id, :run_id, 'constraint-test-away') RETURNING id",
        source_id=source_a,
        run_id=run_a,
    )
    player_id = _insert_id(
        connection,
        "INSERT INTO players (source_id, ingestion_run_id, name) "
        "VALUES (:source_id, :run_id, 'constraint-test-player') RETURNING id",
        source_id=source_a,
        run_id=run_a,
    )

    _assert_integrity_error(
        connection,
        "INSERT INTO teams (source_id, ingestion_run_id, name) "
        "VALUES (:source_id, :run_id, 'mismatched-provenance')",
        source_id=source_a,
        run_id=run_b,
    )
    _assert_integrity_error(
        connection,
        "INSERT INTO matches "
        "(source_id, ingestion_run_id, competition_id, season_id, home_team_id, "
        "away_team_id, status) "
        "VALUES (:source_id, :run_id, :competition_id, :season_id, :home_team_id, "
        ":away_team_id, 'scheduled')",
        source_id=source_a,
        run_id=run_a,
        competition_id=competition_a,
        season_id=season_b,
        home_team_id=team_home,
        away_team_id=team_away,
    )
    _assert_integrity_error(
        connection,
        "INSERT INTO matches "
        "(source_id, ingestion_run_id, competition_id, season_id, home_team_id, "
        "away_team_id, home_score, status) "
        "VALUES (:source_id, :run_id, :competition_id, :season_id, "
        ":home_team_id, :away_team_id, -1, 'scheduled')",
        source_id=source_a,
        run_id=run_a,
        competition_id=competition_a,
        season_id=season_a,
        home_team_id=team_home,
        away_team_id=team_away,
    )
    _assert_integrity_error(
        connection,
        "INSERT INTO matches "
        "(source_id, ingestion_run_id, competition_id, season_id, home_team_id, "
        "away_team_id, status) "
        "VALUES (:source_id, :run_id, :competition_id, NULL, :home_team_id, "
        ":away_team_id, 'scheduled')",
        source_id=source_a,
        run_id=run_a,
        competition_id=competition_a,
        home_team_id=team_home,
        away_team_id=team_away,
    )
    match_id = _insert_id(
        connection,
        "INSERT INTO matches "
        "(source_id, ingestion_run_id, competition_id, season_id, home_team_id, "
        "away_team_id, status) "
        "VALUES (:source_id, :run_id, :competition_id, :season_id, :home_team_id, "
        ":away_team_id, 'scheduled') RETURNING id",
        source_id=source_a,
        run_id=run_a,
        competition_id=competition_a,
        season_id=season_a,
        home_team_id=team_home,
        away_team_id=team_away,
    )
    _assert_integrity_error(
        connection,
        "INSERT INTO events "
        "(source_id, ingestion_run_id, match_id, team_id, period, minute, event_type, raw) "
        "VALUES (:source_id, :run_id, :match_id, :team_id, 0, 0, 'test', '{}'::jsonb)",
        source_id=source_a,
        run_id=run_a,
        match_id=match_id,
        team_id=team_home,
    )
    _assert_integrity_error(
        connection,
        "INSERT INTO player_match_stats "
        "(source_id, ingestion_run_id, match_id, player_id, goals, passes, "
        "passes_completed) "
        "VALUES (:source_id, :run_id, :match_id, :player_id, -1, 1, 2)",
        source_id=source_a,
        run_id=run_a,
        match_id=match_id,
        player_id=player_id,
    )

    external_id_sql = (
        "INSERT INTO external_ids (source_id, entity_type, team_id, external_id) "
        "VALUES (:source_id, 'team', :team_id, 'external-team-1')"
    )
    connection.execute(
        text(external_id_sql),
        {"source_id": source_a, "team_id": team_home},
    )
    _assert_integrity_error(
        connection,
        external_id_sql,
        source_id=source_a,
        team_id=team_home,
    )
    _assert_integrity_error(
        connection,
        "INSERT INTO external_ids "
        "(source_id, entity_type, competition_id, external_id) "
        "VALUES (:source_id, 'team', :competition_id, 'invalid-target')",
        source_id=source_a,
        competition_id=competition_a,
    )
    _assert_integrity_error(
        connection,
        "INSERT INTO external_ids (source_id, entity_type, external_id) "
        "VALUES (:source_id, 'team', 'missing-target')",
        source_id=source_a,
    )

    model_run_id = _insert_id(
        connection,
        "INSERT INTO model_runs "
        "(name, version, parameters, evaluation_metrics, run_at) "
        "VALUES ('constraint-test', 'test-version', '{}'::jsonb, '{}'::jsonb, now()) "
        "RETURNING id",
    )
    metric_sql = (
        "INSERT INTO player_metrics "
        "(player_id, season_id, competition_id, model_run_id, metric_name, value, "
        "minutes_basis) "
        "VALUES (:player_id, :season_id, :competition_id, :model_run_id, "
        "'constraint-test-metric', 1.0, 90)"
    )
    metric_parameters = {
        "player_id": player_id,
        "season_id": season_a,
        "competition_id": competition_a,
        "model_run_id": model_run_id,
    }
    connection.execute(text(metric_sql), metric_parameters)
    _assert_integrity_error(connection, metric_sql, **metric_parameters)
    no_model_metric_sql = (
        "INSERT INTO player_metrics "
        "(player_id, season_id, competition_id, metric_name, value, minutes_basis) "
        "VALUES (:player_id, :season_id, :competition_id, "
        "'constraint-test-no-run', 1.0, 90)"
    )
    no_model_metric_parameters = {
        "player_id": player_id,
        "season_id": season_a,
        "competition_id": competition_a,
    }
    connection.execute(text(no_model_metric_sql), no_model_metric_parameters)
    _assert_integrity_error(
        connection,
        no_model_metric_sql,
        **no_model_metric_parameters,
    )

    _assert_integrity_error(
        connection,
        "DELETE FROM data_sources WHERE id = :source_id",
        source_id=source_a,
    )
