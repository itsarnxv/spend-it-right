"""Live campaign execution. Only the immutable planner approval can authorize activation."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base
from backend.app.models import Identified, Platform, choices, timestamp


class Campaign(Identified, Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('DRAFT','PLANNED','PENDING_APPROVAL','APPROVED',"
            "'ACTIVE','COMPLETED','CANCELLED')",
            name="campaign_state",
        ),
        sa.CheckConstraint("start_date<=end_date AND budget_inr>0", name="campaign_bounds"),
        sa.CheckConstraint("target_creators BETWEEN 4 AND 500", name="campaign_creator_target"),
        sa.CheckConstraint(
            "pricing_mode IN ('COMPETITION_RATE_CARD','MARKETPLACE_CUSTOM')", name="campaign_prices"
        ),
        sa.CheckConstraint(
            "status NOT IN ('ACTIVE','APPROVED','COMPLETED') OR "
            "(plan_id IS NOT NULL AND approved_by=brand_id AND approved_by IS NOT NULL "
            "AND approved_at IS NOT NULL)",
            name="campaign_signed",
        ),
    )
    brand_id: Mapped[UUID] = mapped_column(sa.ForeignKey("brand_profiles.id"), index=True)
    product_id: Mapped[UUID] = mapped_column(sa.ForeignKey("products.id"))
    agency_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("agency_profiles.id"))
    plan_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("planner_plans.id"), unique=True)
    name: Mapped[str]
    objective: Mapped[str]
    brief: Mapped[str]
    target_audience_json: Mapped[dict] = mapped_column(JSONB)
    topics_json: Mapped[list] = mapped_column(JSONB)
    things_to_avoid_json: Mapped[list] = mapped_column(JSONB)
    budget_inr: Mapped[int] = mapped_column(sa.BigInteger)
    target_creators: Mapped[int] = mapped_column(server_default="4")
    pricing_mode: Mapped[str]
    platforms_json: Mapped[list] = mapped_column(JSONB)
    target_locations_json: Mapped[list] = mapped_column(JSONB)
    start_date: Mapped[date]
    end_date: Mapped[date]
    status: Mapped[str]
    approved_by: Mapped[UUID | None] = mapped_column(sa.ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = timestamp()


class CampaignAllocation(Identified, Base):
    __tablename__ = "campaign_allocations"
    __table_args__ = (
        sa.UniqueConstraint("campaign_id", "creator_id"),
        sa.UniqueConstraint("id", "creator_id"),
        sa.CheckConstraint(
            "posts_purchased BETWEEN 1 AND 3 AND allocated_budget_inr BETWEEN 1 AND 350000",
            name="campaign_creator_cap",
        ),
        sa.CheckConstraint(
            "predicted_low>=0 AND predicted_median>=predicted_low "
            "AND predicted_high>=predicted_median",
            name="campaign_interval",
        ),
    )
    campaign_id: Mapped[UUID] = mapped_column(sa.ForeignKey("campaigns.id"))
    creator_id: Mapped[UUID] = mapped_column(sa.ForeignKey("creator_profiles.id"))
    account_id: Mapped[UUID] = mapped_column(sa.ForeignKey("social_accounts.id"))
    platform: Mapped[Platform] = mapped_column(choices(Platform))
    posts_purchased: Mapped[int]
    allocated_budget_inr: Mapped[int]
    predicted_low: Mapped[float]
    predicted_median: Mapped[float]
    predicted_high: Mapped[float]
    selection_rationale: Mapped[str]
    risk_notes: Mapped[str]


class CampaignDeliverable(Identified, Base):
    __tablename__ = "campaign_deliverables"
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["allocation_id", "creator_id"],
            ["campaign_allocations.id", "campaign_allocations.creator_id"],
        ),
        sa.UniqueConstraint("allocation_id", "slot"),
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
    )
    allocation_id: Mapped[UUID]
    creator_id: Mapped[UUID]
    slot: Mapped[int]
    due_date: Mapped[date]
    published_post_url: Mapped[str | None]
    post_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("posts.id"), unique=True)
    ad_disclosure_verified: Mapped[bool] = mapped_column(server_default=sa.false())
    disclosure_reviewer_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("users.id"))
    status: Mapped[str]
    actual_views: Mapped[int | None] = mapped_column(sa.BigInteger)
    actual_engagement: Mapped[int | None] = mapped_column(sa.BigInteger)
    published_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class TrackingLink(Identified, Base):
    __tablename__ = "tracking_links_and_codes"
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["campaign_id", "creator_id"],
            ["campaign_allocations.campaign_id", "campaign_allocations.creator_id"],
        ),
        sa.UniqueConstraint("campaign_id", "creator_id"),
        sa.CheckConstraint(
            "clicks_count>=0 AND conversions_count>=0 AND tracked_revenue_inr>=0",
            name="tracking_totals",
        ),
    )
    campaign_id: Mapped[UUID]
    creator_id: Mapped[UUID]
    short_code: Mapped[str] = mapped_column(unique=True)
    destination_url: Mapped[str]
    promo_code: Mapped[str] = mapped_column(unique=True)
    clicks_count: Mapped[int] = mapped_column(sa.BigInteger, server_default="0")
    conversions_count: Mapped[int] = mapped_column(sa.BigInteger, server_default="0")
    tracked_revenue_inr: Mapped[Decimal] = mapped_column(sa.Numeric(20, 2), server_default="0")


class ConversionEvent(Identified, Base):
    __tablename__ = "conversion_events"
    __table_args__ = (
        sa.CheckConstraint("event_type IN ('CLICK','SITE_VISIT','PURCHASE')", name="event_kind"),
        sa.CheckConstraint(
            "attribution_type IN ('TRACKED_DIRECT','MODEL_ESTIMATED')", name="conversion_origin"
        ),
        sa.CheckConstraint(
            "revenue_inr>=0 AND (event_type='PURCHASE' OR revenue_inr=0)", name="purchase_amount"
        ),
    )
    tracking_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("tracking_links_and_codes.id"), index=True
    )
    event_key: Mapped[str | None] = mapped_column(unique=True)
    event_type: Mapped[str]
    revenue_inr: Mapped[Decimal] = mapped_column(sa.Numeric(16, 2))
    attribution_type: Mapped[str]
    occurred_at: Mapped[datetime] = timestamp()
