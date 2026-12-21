from io import StringIO
from pathlib import Path
from runpy import run_path

from alembic import command
from alembic.config import Config


BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_all_migrations_compile_to_postgresql_sql(monkeypatch) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:password@localhost:5432/entrelinhas_test",
    )
    output = StringIO()
    config = Config(
        str(BACKEND_ROOT / "alembic.ini"),
        output_buffer=output,
    )

    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()

    for table_name in (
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
    ):
        assert f"CREATE TABLE {table_name}" in sql

    assert "GENERATED ALWAYS AS IDENTITY" in sql
    assert "ON DELETE NO ACTION ON UPDATE NO ACTION" in sql
    assert "fk_matches_season_competition" in sql
    assert "fk_matches_ingestion_run_source" in sql
    assert "uq_external_ids_source_entity_external" in sql
    assert "uq_data_sources_source_key" in sql
    assert "source_key TEXT" in sql
    assert "competition_youth BOOLEAN" in sql
    assert "competition_international BOOLEAN" in sql
    assert "records_inserted BIGINT" in sql
    assert "records_updated BIGINT" in sql
    assert "records_rejected BIGINT" in sql
    assert "ck_data_ingestion_runs_nonnegative_operation_counts" in sql
    assert "DO $source_key_backfill$" in sql
    assert "player_metrics_model_run_unique_idx" in sql
    assert "WHERE model_run_id IS NOT NULL" in sql
    assert "player_metrics_no_model_unique_idx" in sql
    assert "WHERE model_run_id IS NULL" in sql

    downgrade_output = StringIO()
    downgrade_config = Config(
        str(BACKEND_ROOT / "alembic.ini"),
        output_buffer=downgrade_output,
    )
    command.downgrade(downgrade_config, "head:base", sql=True)
    downgrade_sql = downgrade_output.getvalue()
    for table_name in (
        "player_metrics",
        "team_match_stats",
        "player_match_stats",
        "external_ids",
        "matches",
        "data_sources",
    ):
        assert f"DROP TABLE {table_name}" in downgrade_sql
    assert 'DROP COLUMN source_key' in downgrade_sql
    assert 'DROP COLUMN competition_youth' in downgrade_sql
    assert 'DROP COLUMN competition_international' in downgrade_sql
    assert 'DROP COLUMN records_inserted' in downgrade_sql
    assert 'DROP COLUMN records_updated' in downgrade_sql
    assert 'DROP COLUMN records_rejected' in downgrade_sql


def test_check_constraint_rename_migration_compiles_to_postgresql_sql(
    monkeypatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:password@localhost:5432/entrelinhas_test",
    )
    migration_path = BACKEND_ROOT / "alembic" / "versions" / (
        "0007_canonical_check_constraint_names.py"
    )
    renames = run_path(str(migration_path))["CHECK_CONSTRAINT_RENAMES"]

    upgrade_output = StringIO()
    upgrade_config = Config(
        str(BACKEND_ROOT / "alembic.ini"),
        output_buffer=upgrade_output,
    )
    command.upgrade(
        upgrade_config,
        "0006_api_query_indexes:0007_canonical_check_names",
        sql=True,
    )
    upgrade_sql = upgrade_output.getvalue()

    for table_name, old_name, new_name in renames:
        assert (
            f'ALTER TABLE "{table_name}" RENAME CONSTRAINT '
            f'"{old_name}" TO "{new_name}"'
        ) in upgrade_sql
    assert "DROP CONSTRAINT" not in upgrade_sql
    assert "ADD CONSTRAINT" not in upgrade_sql

    downgrade_output = StringIO()
    downgrade_config = Config(
        str(BACKEND_ROOT / "alembic.ini"),
        output_buffer=downgrade_output,
    )
    command.downgrade(
        downgrade_config,
        "0007_canonical_check_names:0006_api_query_indexes",
        sql=True,
    )
    downgrade_sql = downgrade_output.getvalue()

    for table_name, old_name, new_name in renames:
        assert (
            f'ALTER TABLE "{table_name}" RENAME CONSTRAINT '
            f'"{new_name}" TO "{old_name}"'
        ) in downgrade_sql
    assert "DROP CONSTRAINT" not in downgrade_sql
    assert "ADD CONSTRAINT" not in downgrade_sql
