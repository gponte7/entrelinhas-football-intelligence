"""Create competitions, seasons, teams, players, and model runs."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0002_core_entities"
down_revision = "0001_sources_runs"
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


def _entity_columns() -> list:
    return [
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("ingestion_run_id", sa.BigInteger(), nullable=False),
    ]


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "competitions",
        *_entity_columns(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("gender", sa.Text(), nullable=True),
        sa.Column("competition_type", sa.Text(), nullable=True),
        _created_at(),
        *_provenance_constraints("competitions"),
        sa.PrimaryKeyConstraint("id", name="pk_competitions"),
    )
    op.create_table(
        "seasons",
        *_entity_columns(),
        sa.Column("competition_id", sa.BigInteger(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        _created_at(),
        *_provenance_constraints("seasons"),
        sa.ForeignKeyConstraint(
            ["competition_id"],
            ["competitions.id"],
            name="fk_seasons_competition",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_seasons"),
        sa.UniqueConstraint(
            "competition_id", "label", name="uq_seasons_competition_label"
        ),
        sa.UniqueConstraint("competition_id", "id", name="uq_seasons_competition_id"),
        sa.CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_seasons_valid_date_range",
        ),
    )
    op.create_table(
        "teams",
        *_entity_columns(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("gender", sa.Text(), nullable=True),
        _created_at(),
        *_provenance_constraints("teams"),
        sa.PrimaryKeyConstraint("id", name="pk_teams"),
    )
    op.create_table(
        "players",
        *_entity_columns(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=True),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("gender", sa.Text(), nullable=True),
        _created_at(),
        *_provenance_constraints("players"),
        sa.PrimaryKeyConstraint("id", name="pk_players"),
    )
    op.create_table(
        "model_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "evaluation_metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("commit_hash", sa.Text(), nullable=True),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_model_runs"),
    )


def downgrade() -> None:
    op.drop_table("model_runs")
    op.drop_table("players")
    op.drop_table("teams")
    op.drop_table("seasons")
    op.drop_table("competitions")
