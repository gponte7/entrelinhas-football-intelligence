"""Rename CHECK constraints to their canonical metadata names."""

from alembic import op


revision = "0007_canonical_check_names"
down_revision = "0006_api_query_indexes"
branch_labels = None
depends_on = None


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


def _rename_constraints(renames: tuple[tuple[str, str, str], ...]) -> None:
    for table_name, old_name, new_name in renames:
        op.execute(
            f'ALTER TABLE "{table_name}" RENAME CONSTRAINT '
            f'"{old_name}" TO "{new_name}"'
        )


def upgrade() -> None:
    _rename_constraints(CHECK_CONSTRAINT_RENAMES)


def downgrade() -> None:
    _rename_constraints(
        tuple(
            (table_name, new_name, old_name)
            for table_name, old_name, new_name in CHECK_CONSTRAINT_RENAMES
        )
    )
