"""Live campaigns and attribution

Revision ID: 004_campaigns_attribution
Revises: 005_social_connect
Create Date: 2026-12-25 22:43:14.064520
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "004_campaigns_attribution"
down_revision = "005_social_connect"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaigns",
        sa.Column("brand_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("agency_id", sa.Uuid(), nullable=True),
        sa.Column("plan_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("objective", sa.String(), nullable=False),
        sa.Column("brief", sa.String(), nullable=False),
        sa.Column("target_audience_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("topics_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("things_to_avoid_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("budget_inr", sa.BigInteger(), nullable=False),
        sa.Column("pricing_mode", sa.String(), nullable=False),
        sa.Column("platforms_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("target_locations_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "pricing_mode IN ('COMPETITION_RATE_CARD','MARKETPLACE_CUSTOM')", name="campaign_prices"
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT','PLANNED','PENDING_APPROVAL','APPROVED',"
            "'ACTIVE','COMPLETED','CANCELLED')",
            name="campaign_state",
        ),
        sa.CheckConstraint(
            "status NOT IN ('ACTIVE','APPROVED','COMPLETED') OR "
            "(plan_id IS NOT NULL AND approved_by=brand_id AND approved_by IS NOT NULL "
            "AND approved_at IS NOT NULL)",
            name="campaign_signed",
        ),
        sa.CheckConstraint("start_date<=end_date AND budget_inr>0", name="campaign_bounds"),
        sa.ForeignKeyConstraint(
            ["agency_id"],
            ["agency_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["brand_id"],
            ["brand_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["planner_plans.id"],
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id"),
    )
    op.create_index(op.f("ix_campaigns_brand_id"), "campaigns", ["brand_id"], unique=False)
    op.create_table(
        "campaign_allocations",
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column(
            "platform",
            sa.Enum(
                "INSTAGRAM",
                "YOUTUBE",
                "TIKTOK",
                "FACEBOOK",
                "LINKEDIN",
                name="platform",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("posts_purchased", sa.Integer(), nullable=False),
        sa.Column("allocated_budget_inr", sa.Integer(), nullable=False),
        sa.Column("predicted_low", sa.Float(), nullable=False),
        sa.Column("predicted_median", sa.Float(), nullable=False),
        sa.Column("predicted_high", sa.Float(), nullable=False),
        sa.Column("selection_rationale", sa.String(), nullable=False),
        sa.Column("risk_notes", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "posts_purchased BETWEEN 1 AND 3 AND allocated_budget_inr BETWEEN 1 AND 350000",
            name="campaign_creator_cap",
        ),
        sa.CheckConstraint(
            "predicted_low>=0 AND predicted_median>=predicted_low "
            "AND predicted_high>=predicted_median",
            name="campaign_interval",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["social_accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["campaigns.id"],
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["creator_profiles.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("campaign_id", "creator_id"),
        sa.UniqueConstraint("id", "creator_id"),
    )
    op.create_table(
        "campaign_deliverables",
        sa.Column("allocation_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("published_post_url", sa.String(), nullable=True),
        sa.Column("post_id", sa.Uuid(), nullable=True),
        sa.Column(
            "ad_disclosure_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("disclosure_reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("actual_views", sa.BigInteger(), nullable=True),
        sa.Column("actual_engagement", sa.BigInteger(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING','SUBMITTED','PUBLISHED','VERIFIED') AND slot BETWEEN 1 AND 3",
            name="deliverable_state",
        ),
        sa.CheckConstraint(
            "status NOT IN ('PUBLISHED','VERIFIED') OR "
            "(ad_disclosure_verified AND published_post_url IS NOT NULL AND post_id IS NOT NULL "
            "AND disclosure_reviewer_id IS NOT NULL)",
            name="publication_disclosed",
        ),
        sa.CheckConstraint("actual_views>=0 AND actual_engagement>=0", name="delivery_counts"),
        sa.ForeignKeyConstraint(
            ["allocation_id", "creator_id"],
            ["campaign_allocations.id", "campaign_allocations.creator_id"],
        ),
        sa.ForeignKeyConstraint(
            ["disclosure_reviewer_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("allocation_id", "slot"),
        sa.UniqueConstraint("post_id"),
    )
    op.create_table(
        "tracking_links_and_codes",
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("short_code", sa.String(), nullable=False),
        sa.Column("destination_url", sa.String(), nullable=False),
        sa.Column("promo_code", sa.String(), nullable=False),
        sa.Column("clicks_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("conversions_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column(
            "tracked_revenue_inr",
            sa.Numeric(precision=20, scale=2),
            server_default="0",
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "clicks_count>=0 AND conversions_count>=0 AND tracked_revenue_inr>=0",
            name="tracking_totals",
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id", "creator_id"],
            ["campaign_allocations.campaign_id", "campaign_allocations.creator_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("campaign_id", "creator_id"),
        sa.UniqueConstraint("promo_code"),
        sa.UniqueConstraint("short_code"),
    )
    op.create_table(
        "conversion_events",
        sa.Column("tracking_id", sa.Uuid(), nullable=False),
        sa.Column("event_key", sa.String(), nullable=True),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("revenue_inr", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("attribution_type", sa.String(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "attribution_type IN ('TRACKED_DIRECT','MODEL_ESTIMATED')", name="conversion_origin"
        ),
        sa.CheckConstraint("event_type IN ('CLICK','SITE_VISIT','PURCHASE')", name="event_kind"),
        sa.CheckConstraint(
            "revenue_inr>=0 AND (event_type='PURCHASE' OR revenue_inr=0)", name="purchase_amount"
        ),
        sa.ForeignKeyConstraint(
            ["tracking_id"],
            ["tracking_links_and_codes.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_key"),
    )
    op.create_index(
        op.f("ix_conversion_events_tracking_id"), "conversion_events", ["tracking_id"], unique=False
    )
    op.execute("""
        CREATE FUNCTION campaign_activation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE proposal jsonb;
        BEGIN
          IF NEW.status NOT IN ('APPROVED','ACTIVE') THEN RETURN NEW; END IF;
          SELECT snapshot INTO proposal FROM plan_approvals
            WHERE plan_id=NEW.plan_id AND approver_id=NEW.brand_id
            AND approved_at=NEW.approved_at;
          IF proposal IS NULL OR proposal->>'data_source_type' IS DISTINCT FROM 'OAUTH_VERIFIED'
             OR proposal->>'campaign_id' IS DISTINCT FROM NEW.id::text
             OR proposal->>'product_id' IS DISTINCT FROM NEW.product_id::text
             OR proposal->>'budget' IS DISTINCT FROM NEW.budget_inr::text
             OR proposal->'allocations' IS DISTINCT FROM (
                SELECT jsonb_object_agg(creator_id::text,jsonb_build_object(
                    'account_id',account_id,'posts',posts_purchased,'inr',allocated_budget_inr))
                FROM campaign_allocations WHERE campaign_id=NEW.id
             ) THEN
             RAISE EXCEPTION 'Campaign must match approved live plan' USING ERRCODE='23514';
          END IF;
          IF NEW.status='ACTIVE' THEN
            PERFORM 1 FROM products WHERE id=NEW.product_id AND brand_id=NEW.brand_id
              AND status='VERIFIED_WITH_LIMITATIONS' AND verified_at<=clock_timestamp()
              AND review_due_at>clock_timestamp() FOR SHARE;
            IF NOT FOUND THEN
              RAISE EXCEPTION 'Current TrustGate approval required' USING ERRCODE='23514';
            END IF;
          END IF;
          RETURN NEW;
        END $$
    """)
    op.execute("""CREATE TRIGGER require_campaign_approval BEFORE INSERT OR UPDATE ON campaigns
                   FOR EACH ROW EXECUTE FUNCTION campaign_activation_guard()""")
    op.execute("""
        CREATE FUNCTION lock_campaign_allocation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP <> 'INSERT' OR NOT EXISTS (
            SELECT 1 FROM campaigns WHERE id=NEW.campaign_id AND status='DRAFT' FOR UPDATE
          ) THEN RAISE EXCEPTION 'Campaign allocations are frozen' USING ERRCODE='23514';
          END IF;
          RETURN NEW;
        END $$
    """)
    op.execute("""CREATE TRIGGER freeze_campaign_allocations
        BEFORE INSERT OR UPDATE OR DELETE ON campaign_allocations
        FOR EACH ROW EXECUTE FUNCTION lock_campaign_allocation()""")


def downgrade() -> None:
    op.drop_index(op.f("ix_conversion_events_tracking_id"), table_name="conversion_events")
    op.drop_table("conversion_events")
    op.drop_table("tracking_links_and_codes")
    op.drop_table("campaign_deliverables")
    op.drop_table("campaign_allocations")
    op.drop_index(op.f("ix_campaigns_brand_id"), table_name="campaigns")
    op.drop_table("campaigns")
    op.execute("DROP FUNCTION campaign_activation_guard()")
    op.execute("DROP FUNCTION lock_campaign_allocation()")
