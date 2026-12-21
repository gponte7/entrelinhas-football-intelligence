"""Add stable source keys and StatsBomb catalog fields."""

from alembic import op
import sqlalchemy as sa


revision = "0008_statsbomb_catalog"
down_revision = "0007_canonical_check_names"
branch_labels = None
depends_on = None


SOURCE_KEY_BACKFILL = """
DO $source_key_backfill$
DECLARE
    duplicate_source_ids TEXT;
    unmapped_source_ids TEXT;
BEGIN
    SELECT string_agg(id::text, ', ' ORDER BY id)
    INTO duplicate_source_ids
    FROM data_sources
    WHERE provider = 'StatsBomb' AND name = 'StatsBomb Open Data'
    HAVING count(*) > 1;

    IF duplicate_source_ids IS NOT NULL THEN
        RAISE EXCEPTION
            'Cannot assign source_key: multiple legacy rows match the '
            'StatsBomb Open Data mapping (ids: %). Resolve duplicates first.',
            duplicate_source_ids;
    END IF;

    SELECT string_agg(id::text, ', ' ORDER BY id)
    INTO unmapped_source_ids
    FROM data_sources
    WHERE provider IS DISTINCT FROM 'StatsBomb'
       OR name IS DISTINCT FROM 'StatsBomb Open Data';

    IF unmapped_source_ids IS NOT NULL THEN
        RAISE EXCEPTION
            'Cannot assign source_key: legacy data_sources rows have no '
            'approved mapping (ids: %). Add explicit mappings before upgrading.',
            unmapped_source_ids;
    END IF;

    UPDATE data_sources
    SET source_key = 'statsbomb.open-data'
    WHERE provider = 'StatsBomb' AND name = 'StatsBomb Open Data';
END
$source_key_backfill$;
"""


def upgrade() -> None:
    op.add_column(
        "competitions",
        sa.Column("competition_youth", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "competitions",
        sa.Column("competition_international", sa.Boolean(), nullable=True),
    )

    op.add_column(
        "data_sources",
        sa.Column("source_key", sa.Text(), nullable=True),
    )
    op.execute(SOURCE_KEY_BACKFILL)
    op.alter_column(
        "data_sources",
        "source_key",
        existing_type=sa.Text(),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_data_sources_source_key",
        "data_sources",
        ["source_key"],
    )

    op.add_column(
        "data_ingestion_runs",
        sa.Column(
            "records_inserted",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "data_ingestion_runs",
        sa.Column(
            "records_updated",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "data_ingestion_runs",
        sa.Column(
            "records_rejected",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "nonnegative_operation_counts",
        "data_ingestion_runs",
        "records_inserted >= 0 AND records_updated >= 0 "
        "AND records_rejected >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "nonnegative_operation_counts",
        "data_ingestion_runs",
        type_="check",
    )
    op.drop_column("data_ingestion_runs", "records_rejected")
    op.drop_column("data_ingestion_runs", "records_updated")
    op.drop_column("data_ingestion_runs", "records_inserted")
    op.drop_constraint(
        "uq_data_sources_source_key",
        "data_sources",
        type_="unique",
    )
    op.drop_column("data_sources", "source_key")
    op.drop_column("competitions", "competition_international")
    op.drop_column("competitions", "competition_youth")