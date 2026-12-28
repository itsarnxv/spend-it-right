"""intelligence

Revision ID: 004_intelligence
Revises: 003_planner_approvals
Create Date: 2026-12-25 15:42:25.497847
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "004_intelligence"
down_revision = "003_planner_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "graph_nodes",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("properties", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "intelligence_runs",
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("stages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sources", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("feed", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "public_advertisements",
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("ad_external_id", sa.String(), nullable=False),
        sa.Column("advertiser_name", sa.String(), nullable=False),
        sa.Column("brand_id", sa.String(), nullable=True),
        sa.Column("creative_url", sa.String(), nullable=True),
        sa.Column("ad_copy", sa.String(), nullable=True),
        sa.Column("product_category", sa.String(), nullable=True),
        sa.Column("cta_text", sa.String(), nullable=True),
        sa.Column("landing_page_url", sa.String(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_source_label", sa.String(), nullable=False),
        sa.CheckConstraint("last_seen_at >= first_seen_at", name="ad_chronology"),
        sa.PrimaryKeyConstraint("platform", "ad_external_id"),
    )
    op.create_index(
        op.f("ix_public_advertisements_first_seen_at"),
        "public_advertisements",
        ["first_seen_at"],
        unique=False,
    )
    op.create_table(
        "graph_edges",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("target", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("evidence_source", sa.String(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("properties", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "kind <> 'RIPPLED_FROM' OR (confidence IS NOT NULL "
            "AND evidence_source IS NOT NULL AND evidence_source IN "
            "('HASHTAG','MENTION','LINK','CREATOR_SUBMITTED'))",
            name="ripple_provenance",
        ),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name="edge_confidence"),
        sa.ForeignKeyConstraint(["source"], ["graph_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target"], ["graph_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_graph_edges_source"), "graph_edges", ["source"], unique=False)
    op.create_index(op.f("ix_graph_edges_target"), "graph_edges", ["target"], unique=False)
    op.create_table(
        "campaign_events",
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_table(
        "prediction_deltas",
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("predicted", sa.Float(), nullable=False),
        sa.Column("actual", sa.Float(), nullable=False),
        sa.Column("delta", sa.Float(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["campaign_events.event_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("event_id"),
    )


def downgrade() -> None:
    op.drop_table("prediction_deltas")
    op.drop_table("campaign_events")
    op.drop_index(op.f("ix_graph_edges_target"), table_name="graph_edges")
    op.drop_index(op.f("ix_graph_edges_source"), table_name="graph_edges")
    op.drop_table("graph_edges")
    op.drop_index(
        op.f("ix_public_advertisements_first_seen_at"), table_name="public_advertisements"
    )
    op.drop_table("public_advertisements")
    op.drop_table("intelligence_runs")
    op.drop_table("graph_nodes")
