"""Create external IDs and match facts."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0004_match_facts"
down_revision = "0003_matches"
branch_labels = None
depends_on = None


def _provenance_constraints(table_name: str) -> list:
    return [
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=f"fk_{table_name}_source",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["source_id", "ingestion_run_id"],
            ["data_ingestion_runs.source_id", "data_ingestion_runs.id"],
            name=f"fk_{table_name}_ingestion_run_source",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
    ]


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        nullable=False,
    )


def _stats_columns(entity_column: str) -> list:
    return [
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("ingestion_run_id", sa.BigInteger(), nullable=False),
        sa.Column("match_id", sa.BigInteger(), nullable=False),
        sa.Column(entity_column, sa.BigInteger(), nullable=False),
        sa.Column("minutes_played", sa.Numeric(6, 2), nullable=True),
        sa.Column("goals", sa.Integer(), nullable=True),
        sa.Column("assists", sa.Integer(), nullable=True),
        sa.Column("shots", sa.Integer(), nullable=True),
        sa.Column("passes", sa.Integer(), nullable=True),
        sa.Column("passes_completed", sa.Integer(), nullable=True),
        sa.Column("defensive_actions", sa.Integer(), nullable=True),
        _created_at(),
    ]


def _stats_constraints(table_name: str, entity_column: str) -> list:
    entity_table = "players" if entity_column == "player_id" else "teams"
    entity_name = "player" if entity_column == "player_id" else "team"
    return [
        *_provenance_constraints(table_name),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=f"fk_{table_name}_match",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            [entity_column],
            [f"{entity_table}.id"],
            name=f"fk_{table_name}_{entity_name}",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table_name}"),
        sa.UniqueConstraint(
            "match_id",
            entity_column,
            name=f"uq_{table_name}_match_{entity_name}",
        ),
        sa.CheckConstraint(
            "(goals IS NULL OR goals >= 0) AND "
            "(assists IS NULL OR assists >= 0) AND "
            "(shots IS NULL OR shots >= 0) AND "
            "(passes IS NULL OR passes >= 0) AND "
            "(passes_completed IS NULL OR passes_completed >= 0) AND "
            "(defensive_actions IS NULL OR defensive_actions >= 0)",
            name=f"ck_{table_name}_nonnegative_counts",
        ),
        sa.CheckConstraint(
            "passes_completed IS NULL OR passes IS NULL OR passes_completed <= passes",
            name=f"ck_{table_name}_completed_passes_lte_passes",
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "external_ids",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("competition_id", sa.BigInteger(), nullable=True),
        sa.Column("season_id", sa.BigInteger(), nullable=True),
        sa.Column("team_id", sa.BigInteger(), nullable=True),
        sa.Column("player_id", sa.BigInteger(), nullable=True),
        sa.Column("match_id", sa.BigInteger(), nullable=True),
        sa.Column("external_id", sa.Text(), nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name="fk_external_ids_source",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["competition_id"],
            ["competitions.id"],
            name="fk_external_ids_competition",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.id"],
            name="fk_external_ids_season",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name="fk_external_ids_team",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name="fk_external_ids_player",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name="fk_external_ids_match",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_external_ids"),
        sa.UniqueConstraint(
            "source_id",
            "entity_type",
            "external_id",
            name="uq_external_ids_source_entity_external",
        ),
        sa.CheckConstraint(
            "entity_type IN ('competition', 'season', 'team', 'player', 'match')",
            name="ck_external_ids_entity_type_values",
        ),
        sa.CheckConstraint(
            "(entity_type = 'competition' AND competition_id IS NOT NULL "
            "AND season_id IS NULL AND team_id IS NULL AND player_id IS NULL AND match_id IS NULL) OR "
            "(entity_type = 'season' AND competition_id IS NULL AND season_id IS NOT NULL "
            "AND team_id IS NULL AND player_id IS NULL AND match_id IS NULL) OR "
            "(entity_type = 'team' AND competition_id IS NULL AND season_id IS NULL "
            "AND team_id IS NOT NULL AND player_id IS NULL AND match_id IS NULL) OR "
            "(entity_type = 'player' AND competition_id IS NULL AND season_id IS NULL "
            "AND team_id IS NULL AND player_id IS NOT NULL AND match_id IS NULL) OR "
            "(entity_type = 'match' AND competition_id IS NULL AND season_id IS NULL "
            "AND team_id IS NULL AND player_id IS NULL AND match_id IS NOT NULL)",
            name="ck_external_ids_entity_type_target",
        ),
    )
    op.create_table(
        "lineups",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("ingestion_run_id", sa.BigInteger(), nullable=False),
        sa.Column("match_id", sa.BigInteger(), nullable=False),
        sa.Column("team_id", sa.BigInteger(), nullable=False),
        sa.Column("player_id", sa.BigInteger(), nullable=False),
        sa.Column("jersey_number", sa.SmallInteger(), nullable=True),
        sa.Column("starting_position", sa.Text(), nullable=True),
        sa.Column("is_starter", sa.Boolean(), nullable=False),
        sa.Column("minutes_played", sa.Numeric(6, 2), nullable=True),
        _created_at(),
        *_provenance_constraints("lineups"),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name="fk_lineups_match",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name="fk_lineups_team",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name="fk_lineups_player",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lineups"),
        sa.UniqueConstraint("match_id", "player_id", name="uq_lineups_match_player"),
        sa.CheckConstraint(
            "(jersey_number IS NULL OR jersey_number >= 0) AND "
            "(minutes_played IS NULL OR minutes_played >= 0)",
            name="ck_lineups_nonnegative_jersey_minutes",
        ),
    )
    op.create_table(
        "events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("ingestion_run_id", sa.BigInteger(), nullable=False),
        sa.Column("match_id", sa.BigInteger(), nullable=False),
        sa.Column("team_id", sa.BigInteger(), nullable=False),
        sa.Column("player_id", sa.BigInteger(), nullable=True),
        sa.Column("period", sa.SmallInteger(), nullable=False),
        sa.Column("minute", sa.SmallInteger(), nullable=False),
        sa.Column("second", sa.SmallInteger(), nullable=True),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("location_x", sa.Numeric(8, 3), nullable=True),
        sa.Column("location_y", sa.Numeric(8, 3), nullable=True),
        sa.Column("possession", sa.Integer(), nullable=True),
        sa.Column("play_pattern", sa.Text(), nullable=True),
        sa.Column(
            "raw",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        _created_at(),
        *_provenance_constraints("events"),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name="fk_events_match",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.id"],
            name="fk_events_team",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name="fk_events_player",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_events"),
        sa.CheckConstraint(
            "period > 0 AND minute >= 0 AND "
            "(second IS NULL OR second BETWEEN 0 AND 59)",
            name="ck_events_valid_event_time",
        ),
    )
    op.create_table(
        "player_match_stats",
        *_stats_columns("player_id"),
        *_stats_constraints("player_match_stats", "player_id"),
    )
    op.create_table(
        "team_match_stats",
        *_stats_columns("team_id"),
        *_stats_constraints("team_match_stats", "team_id"),
    )


def downgrade() -> None:
    op.drop_table("team_match_stats")
    op.drop_table("player_match_stats")
    op.drop_table("events")
    op.drop_table("lineups")
    op.drop_table("external_ids")
