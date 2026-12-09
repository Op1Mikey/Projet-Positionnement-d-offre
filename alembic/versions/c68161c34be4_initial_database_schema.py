
"""initial database schema

Revision ID: c68161c34be4
Revises:
Create Date: 2026-12-07 16:42:07.843332
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c68161c34be4"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. SOURCES
    op.create_table(
        "sources",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("operator", sa.String(30), nullable=False),
        sa.Column("source_name", sa.String(150), nullable=False),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("TRUE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "operator IN ('YAS', 'ORANGE', 'AIRTEL')",
            name="chk_sources_operator",
        ),
    )

    # 2. COLLECTION RUNS
    op.create_table(
        "collection_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(20), server_default=sa.text("'running'"), nullable=False),
        sa.Column("offers_found", sa.Integer(), server_default=sa.text("0")),
        sa.Column("error_message", sa.Text()),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.CheckConstraint(
            "status IN ('running', 'success', 'failed', 'partial')",
            name="chk_collection_status",
        ),
    )

    # 3. OBSERVATIONS
    op.create_table(
        "observations",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("collection_run_id", sa.BigInteger()),
        sa.Column("collected_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(), nullable=False),
        sa.Column("content_hash", sa.String(128)),
        sa.Column("processing_status", sa.String(20), server_default=sa.text("'pending'"), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.ForeignKeyConstraint(["collection_run_id"], ["collection_runs.id"]),
        sa.CheckConstraint(
            "processing_status IN ('pending', 'processed', 'error')",
            name="chk_observation_status",
        ),
    )

    # 4. OFFERS
    # La colonne family sera ajoutée par la migration a93e298205e8.
    op.create_table(
        "offers",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("operator", sa.String(30), nullable=False),
        sa.Column("offer_key", sa.String(150), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("subcategory", sa.String(100)),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("TRUE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "operator IN ('YAS', 'ORANGE', 'AIRTEL')",
            name="chk_offers_operator",
        ),
        sa.UniqueConstraint(
            "operator", "offer_key",
            name="uq_offer_operator_key",
        ),
    )

    # 5. OFFER VERSIONS
    op.create_table(
        "offer_versions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("offer_id", sa.BigInteger(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("observation_id", sa.BigInteger()),
        sa.Column("offer_name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("price", sa.Numeric(15, 2)),
        sa.Column("currency", sa.String(10), server_default=sa.text("'Ar'"), nullable=False),
        sa.Column("validity_value", sa.Numeric(10, 2)),
        sa.Column("validity_unit", sa.String(30)),
        sa.Column("activation_code", sa.String(100)),
        sa.Column("valid_from", sa.DateTime(timezone=True)),
        sa.Column("valid_until", sa.DateTime(timezone=True)),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["offer_id"], ["offers.id"]),
        sa.ForeignKeyConstraint(["observation_id"], ["observations.id"]),
        sa.CheckConstraint(
            "price IS NULL OR price >= 0",
            name="chk_offer_price",
        ),
        sa.CheckConstraint(
            "version_number > 0",
            name="chk_version_number",
        ),
        sa.UniqueConstraint(
            "offer_id", "version_number",
            name="uq_offer_version",
        ),
    )

    # 6. OFFER RIGHTS
    op.create_table(
        "offer_rights",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("offer_version_id", sa.BigInteger(), nullable=False),
        sa.Column("right_type", sa.String(30), nullable=False),
        sa.Column("quantity", sa.Numeric(15, 2)),
        sa.Column("unit", sa.String(30)),
        sa.Column("description", sa.Text()),
        sa.Column("conditions", sa.Text()),
        sa.ForeignKeyConstraint(
            ["offer_version_id"],
            ["offer_versions.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "right_type IN ('internet', 'calls', 'sms', 'social', 'other')",
            name="chk_right_type",
        ),
        sa.CheckConstraint(
            "quantity IS NULL OR quantity >= 0",
            name="chk_right_quantity",
        ),
    )

    # INDEX
    op.create_index("idx_sources_operator", "sources", ["operator"])
    op.create_index("idx_collection_runs_source", "collection_runs", ["source_id"])
    op.create_index("idx_observations_collected_at", "observations", ["collected_at"])
    op.create_index("idx_offers_operator", "offers", ["operator"])
    op.create_index("idx_offer_versions_offer", "offer_versions", ["offer_id"])
    op.create_index("idx_offer_rights_version", "offer_rights", ["offer_version_id"])


def downgrade() -> None:
    op.drop_index("idx_offer_rights_version", table_name="offer_rights")
    op.drop_index("idx_offer_versions_offer", table_name="offer_versions")
    op.drop_index("idx_offers_operator", table_name="offers")
    op.drop_index("idx_observations_collected_at", table_name="observations")
    op.drop_index("idx_collection_runs_source", table_name="collection_runs")
    op.drop_index("idx_sources_operator", table_name="sources")

    op.drop_table("offer_rights")
    op.drop_table("offer_versions")
    op.drop_table("offers")
    op.drop_table("observations")
    op.drop_table("collection_runs")
    op.drop_table("sources")
