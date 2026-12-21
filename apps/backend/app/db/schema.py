from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB


metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)


def _id() -> Column:
    return Column("id", BigInteger, Identity(always=True), primary_key=True)


def _created_at() -> Column:
    return Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


def _provenance_constraints(table_name: str) -> list[ForeignKeyConstraint]:
    return [
        ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=f"fk_{table_name}_source",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        ForeignKeyConstraint(
            ["source_id", "ingestion_run_id"],
            ["data_ingestion_runs.source_id", "data_ingestion_runs.id"],
            name=f"fk_{table_name}_ingestion_run_source",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
    ]


Table(
    "data_sources",
    metadata,
    _id(),
    Column("source_key", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("provider", Text),
    _created_at(),
    UniqueConstraint("source_key", name="uq_data_sources_source_key"),
)

Table(
    "data_ingestion_runs",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("status", Text, nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True)),
    Column("source_version", Text),
    Column("records_read", BigInteger, nullable=False, server_default=text("0")),
    Column("records_written", BigInteger, nullable=False, server_default=text("0")),
    Column("records_inserted", BigInteger, nullable=False, server_default=text("0")),
    Column("records_updated", BigInteger, nullable=False, server_default=text("0")),
    Column("records_rejected", BigInteger, nullable=False, server_default=text("0")),
    Column("error_message", Text),
    _created_at(),
    ForeignKeyConstraint(
        ["source_id"],
        ["data_sources.id"],
        name="fk_data_ingestion_runs_source",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    UniqueConstraint("source_id", "id", name="uq_data_ingestion_runs_source_id"),
    CheckConstraint(
        "status IN ('running', 'succeeded', 'failed')", name="status_values"
    ),
    CheckConstraint(
        "records_read >= 0 AND records_written >= 0", name="nonnegative_counts"
    ),
    CheckConstraint(
        "records_inserted >= 0 AND records_updated >= 0 AND records_rejected >= 0",
        name="nonnegative_operation_counts",
    ),
    CheckConstraint(
        "finished_at IS NULL OR finished_at >= started_at", name="valid_finished_at"
    ),
)

Table(
    "competitions",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("ingestion_run_id", BigInteger, nullable=False),
    Column("name", Text, nullable=False),
    Column("country", Text),
    Column("gender", Text),
    Column("competition_type", Text),
    Column("competition_youth", Boolean),
    Column("competition_international", Boolean),
    _created_at(),
    *_provenance_constraints("competitions"),
)

Table(
    "seasons",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("ingestion_run_id", BigInteger, nullable=False),
    Column("competition_id", BigInteger, nullable=False),
    Column("label", Text, nullable=False),
    Column("start_date", Date),
    Column("end_date", Date),
    _created_at(),
    *_provenance_constraints("seasons"),
    ForeignKeyConstraint(
        ["competition_id"],
        ["competitions.id"],
        name="fk_seasons_competition",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    UniqueConstraint("competition_id", "label", name="uq_seasons_competition_label"),
    UniqueConstraint("competition_id", "id", name="uq_seasons_competition_id"),
    CheckConstraint(
        "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
        name="valid_date_range",
    ),
)

Table(
    "teams",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("ingestion_run_id", BigInteger, nullable=False),
    Column("name", Text, nullable=False),
    Column("country", Text),
    Column("gender", Text),
    _created_at(),
    *_provenance_constraints("teams"),
)

Table(
    "players",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("ingestion_run_id", BigInteger, nullable=False),
    Column("name", Text, nullable=False),
    Column("birth_date", Date),
    Column("country", Text),
    Column("gender", Text),
    _created_at(),
    *_provenance_constraints("players"),
)

Table(
    "model_runs",
    metadata,
    _id(),
    Column("name", Text, nullable=False),
    Column("version", Text, nullable=False),
    Column("parameters", JSONB, nullable=False),
    Column("evaluation_metrics", JSONB, nullable=False),
    Column("run_at", DateTime(timezone=True), nullable=False),
    Column("commit_hash", Text),
    _created_at(),
)

Table(
    "matches",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("ingestion_run_id", BigInteger, nullable=False),
    Column("competition_id", BigInteger, nullable=False),
    Column("season_id", BigInteger, nullable=False),
    Column("home_team_id", BigInteger, nullable=False),
    Column("away_team_id", BigInteger, nullable=False),
    Column("kickoff", DateTime(timezone=True)),
    Column("home_score", SmallInteger),
    Column("away_score", SmallInteger),
    Column("status", Text, nullable=False),
    _created_at(),
    *_provenance_constraints("matches"),
    ForeignKeyConstraint(
        ["competition_id"],
        ["competitions.id"],
        name="fk_matches_competition",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["competition_id", "season_id"],
        ["seasons.competition_id", "seasons.id"],
        name="fk_matches_season_competition",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["home_team_id"],
        ["teams.id"],
        name="fk_matches_home_team",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["away_team_id"],
        ["teams.id"],
        name="fk_matches_away_team",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    CheckConstraint("home_team_id <> away_team_id", name="different_teams"),
    CheckConstraint(
        "status IN ('scheduled', 'live', 'completed', 'postponed', 'cancelled', 'abandoned')",
        name="status_values",
    ),
    CheckConstraint(
        "(home_score IS NULL OR home_score >= 0) AND "
        "(away_score IS NULL OR away_score >= 0)",
        name="nonnegative_scores",
    ),
)
Index(
    "ix_matches_season_kickoff_id",
    metadata.tables["matches"].c.season_id,
    metadata.tables["matches"].c.kickoff.desc(),
    metadata.tables["matches"].c.id.desc(),
)

Table(
    "external_ids",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("entity_type", Text, nullable=False),
    Column("competition_id", BigInteger),
    Column("season_id", BigInteger),
    Column("team_id", BigInteger),
    Column("player_id", BigInteger),
    Column("match_id", BigInteger),
    Column("external_id", Text, nullable=False),
    _created_at(),
    ForeignKeyConstraint(
        ["source_id"],
        ["data_sources.id"],
        name="fk_external_ids_source",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["competition_id"],
        ["competitions.id"],
        name="fk_external_ids_competition",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["season_id"],
        ["seasons.id"],
        name="fk_external_ids_season",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["team_id"],
        ["teams.id"],
        name="fk_external_ids_team",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["player_id"],
        ["players.id"],
        name="fk_external_ids_player",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["match_id"],
        ["matches.id"],
        name="fk_external_ids_match",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    UniqueConstraint(
        "source_id",
        "entity_type",
        "external_id",
        name="uq_external_ids_source_entity_external",
    ),
    CheckConstraint(
        "entity_type IN ('competition', 'season', 'team', 'player', 'match')",
        name="entity_type_values",
    ),
    CheckConstraint(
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
        name="entity_type_target",
    ),
)
Table(
    "lineups",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("ingestion_run_id", BigInteger, nullable=False),
    Column("match_id", BigInteger, nullable=False),
    Column("team_id", BigInteger, nullable=False),
    Column("player_id", BigInteger, nullable=False),
    Column("jersey_number", SmallInteger),
    Column("starting_position", Text),
    Column("is_starter", Boolean, nullable=False),
    Column("minutes_played", Numeric(6, 2)),
    _created_at(),
    *_provenance_constraints("lineups"),
    ForeignKeyConstraint(
        ["match_id"],
        ["matches.id"],
        name="fk_lineups_match",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["team_id"],
        ["teams.id"],
        name="fk_lineups_team",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["player_id"],
        ["players.id"],
        name="fk_lineups_player",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    UniqueConstraint("match_id", "player_id", name="uq_lineups_match_player"),
    CheckConstraint(
        "(jersey_number IS NULL OR jersey_number >= 0) AND "
        "(minutes_played IS NULL OR minutes_played >= 0)",
        name="nonnegative_jersey_minutes",
    ),
)

Table(
    "events",
    metadata,
    _id(),
    Column("source_id", BigInteger, nullable=False),
    Column("ingestion_run_id", BigInteger, nullable=False),
    Column("match_id", BigInteger, nullable=False),
    Column("team_id", BigInteger, nullable=False),
    Column("player_id", BigInteger),
    Column("period", SmallInteger, nullable=False),
    Column("minute", SmallInteger, nullable=False),
    Column("second", SmallInteger),
    Column("event_type", Text, nullable=False),
    Column("location_x", Numeric(8, 3)),
    Column("location_y", Numeric(8, 3)),
    Column("possession", Integer),
    Column("play_pattern", Text),
    Column("raw", JSONB, nullable=False),
    _created_at(),
    *_provenance_constraints("events"),
    ForeignKeyConstraint(
        ["match_id"],
        ["matches.id"],
        name="fk_events_match",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["team_id"],
        ["teams.id"],
        name="fk_events_team",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["player_id"],
        ["players.id"],
        name="fk_events_player",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    CheckConstraint(
        "period > 0 AND minute >= 0 AND "
        "(second IS NULL OR second BETWEEN 0 AND 59)",
        name="valid_event_time",
    ),
)
Index(
    "ix_events_match_type_time",
    metadata.tables["events"].c.match_id,
    metadata.tables["events"].c.event_type,
    metadata.tables["events"].c.period,
    metadata.tables["events"].c.minute,
    metadata.tables["events"].c.second,
    metadata.tables["events"].c.id,
)


def _stats_columns(entity_column: str) -> list[Column]:
    return [
        _id(),
        Column("source_id", BigInteger, nullable=False),
        Column("ingestion_run_id", BigInteger, nullable=False),
        Column("match_id", BigInteger, nullable=False),
        Column(entity_column, BigInteger, nullable=False),
        Column("minutes_played", Numeric(6, 2)),
        Column("goals", Integer),
        Column("assists", Integer),
        Column("shots", Integer),
        Column("passes", Integer),
        Column("passes_completed", Integer),
        Column("defensive_actions", Integer),
        _created_at(),
    ]


def _stats_constraints(table_name: str, entity_column: str) -> list:
    return [
        *_provenance_constraints(table_name),
        ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=f"fk_{table_name}_match",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        ForeignKeyConstraint(
            [entity_column],
            [f"{'players' if entity_column == 'player_id' else 'teams'}.id"],
            name=f"fk_{table_name}_{'player' if entity_column == 'player_id' else 'team'}",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        UniqueConstraint(
            "match_id", entity_column, name=f"uq_{table_name}_match_{entity_column[:-3]}"
        ),
        CheckConstraint(
            "(goals IS NULL OR goals >= 0) AND "
            "(assists IS NULL OR assists >= 0) AND "
            "(shots IS NULL OR shots >= 0) AND "
            "(passes IS NULL OR passes >= 0) AND "
            "(passes_completed IS NULL OR passes_completed >= 0) AND "
            "(defensive_actions IS NULL OR defensive_actions >= 0)",
            name="nonnegative_counts",
        ),
        CheckConstraint(
            "passes_completed IS NULL OR passes IS NULL OR passes_completed <= passes",
            name="completed_passes_lte_passes",
        ),
    ]


Table(
    "player_match_stats",
    metadata,
    *_stats_columns("player_id"),
    *_stats_constraints("player_match_stats", "player_id"),
)
Index(
    "ix_player_match_stats_player_match",
    metadata.tables["player_match_stats"].c.player_id,
    metadata.tables["player_match_stats"].c.match_id,
)

Table(
    "team_match_stats",
    metadata,
    *_stats_columns("team_id"),
    *_stats_constraints("team_match_stats", "team_id"),
)

Table(
    "player_metrics",
    metadata,
    _id(),
    Column("player_id", BigInteger, nullable=False),
    Column("season_id", BigInteger, nullable=False),
    Column("competition_id", BigInteger, nullable=False),
    Column("model_run_id", BigInteger),
    Column("metric_name", Text, nullable=False),
    Column("value", Numeric, nullable=False),
    Column("minutes_basis", Numeric(8, 2), nullable=False),
    _created_at(),
    ForeignKeyConstraint(
        ["player_id"],
        ["players.id"],
        name="fk_player_metrics_player",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["competition_id"],
        ["competitions.id"],
        name="fk_player_metrics_competition",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["competition_id", "season_id"],
        ["seasons.competition_id", "seasons.id"],
        name="fk_player_metrics_season_competition",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    ForeignKeyConstraint(
        ["model_run_id"],
        ["model_runs.id"],
        name="fk_player_metrics_model_run",
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    ),
    CheckConstraint("minutes_basis >= 0", name="nonnegative_minutes_basis"),
)

Index(
    "player_metrics_model_run_unique_idx",
    metadata.tables["player_metrics"].c.player_id,
    metadata.tables["player_metrics"].c.season_id,
    metadata.tables["player_metrics"].c.competition_id,
    metadata.tables["player_metrics"].c.metric_name,
    metadata.tables["player_metrics"].c.model_run_id,
    unique=True,
    postgresql_where=text("model_run_id IS NOT NULL"),
)
Index(
    "player_metrics_no_model_unique_idx",
    metadata.tables["player_metrics"].c.player_id,
    metadata.tables["player_metrics"].c.season_id,
    metadata.tables["player_metrics"].c.competition_id,
    metadata.tables["player_metrics"].c.metric_name,
    unique=True,
    postgresql_where=text("model_run_id IS NULL"),
)
