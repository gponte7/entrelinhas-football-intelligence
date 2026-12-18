"""Create derived player metrics and their partial unique indexes."""

from alembic import op
import sqlalchemy as sa


revision = "0005_player_metrics"
down_revision = "0004_match_facts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "player_metrics",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("player_id", sa.BigInteger(), nullable=False),
        sa.Column("season_id", sa.BigInteger(), nullable=False),
        sa.Column("competition_id", sa.BigInteger(), nullable=False),
        sa.Column("model_run_id", sa.BigInteger(), nullable=True),
        sa.Column("metric_name", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=False),
        sa.Column("minutes_basis", sa.Numeric(8, 2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.id"],
            name="fk_player_metrics_player",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["competition_id"],
            ["competitions.id"],
            name="fk_player_metrics_competition",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["competition_id", "season_id"],
            ["seasons.competition_id", "seasons.id"],
            name="fk_player_metrics_season_competition",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["model_run_id"],
            ["model_runs.id"],
            name="fk_player_metrics_model_run",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_player_metrics"),
        sa.CheckConstraint(
            "minutes_basis >= 0",
            name="ck_player_metrics_nonnegative_minutes_basis",
        ),
    )
    op.create_index(
        "player_metrics_model_run_unique_idx",
        "player_metrics",
        [
            "player_id",
            "season_id",
            "competition_id",
            "metric_name",
            "model_run_id",
        ],
        unique=True,
        postgresql_where=sa.text("model_run_id IS NOT NULL"),
    )
    op.create_index(
        "player_metrics_no_model_unique_idx",
        "player_metrics",
        ["player_id", "season_id", "competition_id", "metric_name"],
        unique=True,
        postgresql_where=sa.text("model_run_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("player_metrics_no_model_unique_idx", table_name="player_metrics")
    op.drop_index("player_metrics_model_run_unique_idx", table_name="player_metrics")
    op.drop_table("player_metrics")
