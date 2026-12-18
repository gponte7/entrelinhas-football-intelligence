"""Add indexes used by the documented API queries."""

from alembic import op
import sqlalchemy as sa


revision = "0006_api_query_indexes"
down_revision = "0005_player_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_matches_season_kickoff_id",
        "matches",
        ["season_id", sa.text("kickoff DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_events_match_type_time",
        "events",
        ["match_id", "event_type", "period", "minute", "second", "id"],
    )
    op.create_index(
        "ix_player_match_stats_player_match",
        "player_match_stats",
        ["player_id", "match_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_player_match_stats_player_match", table_name="player_match_stats"
    )
    op.drop_index("ix_events_match_type_time", table_name="events")
    op.drop_index("ix_matches_season_kickoff_id", table_name="matches")
