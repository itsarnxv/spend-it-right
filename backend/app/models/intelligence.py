"""Live intelligence storage. No offline dataset identifiers enter these tables."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base
from backend.app.models import Identified, timestamp


class GraphNode(Base):
    __tablename__ = "graph_nodes"
    id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    label: Mapped[str]
    properties: Mapped[dict] = mapped_column(JSONB)


class GraphEdge(Base):
    __tablename__ = "graph_edges"
    id: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(
        sa.ForeignKey("graph_nodes.id", ondelete="CASCADE"), index=True
    )
    target: Mapped[str] = mapped_column(
        sa.ForeignKey("graph_nodes.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str]
    evidence_source: Mapped[str | None]
    confidence: Mapped[float | None]
    properties: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name="edge_confidence"),
        sa.CheckConstraint(
            "kind <> 'RIPPLED_FROM' OR (confidence IS NOT NULL "
            "AND evidence_source IS NOT NULL AND evidence_source IN "
            "('HASHTAG','MENTION','LINK','CREATOR_SUBMITTED'))",
            name="ripple_provenance",
        ),
    )


class PublicAdvertisement(Base):
    __tablename__ = "public_advertisements"
    __table_args__ = (sa.CheckConstraint("last_seen_at >= first_seen_at", name="ad_chronology"),)
    platform: Mapped[str] = mapped_column(primary_key=True)
    ad_external_id: Mapped[str] = mapped_column(primary_key=True)
    advertiser_name: Mapped[str]
    brand_id: Mapped[str | None]
    creative_url: Mapped[str | None]
    ad_copy: Mapped[str | None]
    product_category: Mapped[str | None]
    cta_text: Mapped[str | None]
    landing_page_url: Mapped[str | None]
    first_seen_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), index=True)
    last_seen_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    data_source_label: Mapped[str]


class CampaignEvent(Base):
    __tablename__ = "campaign_events"
    event_id: Mapped[str] = mapped_column(primary_key=True)
    post_id: Mapped[UUID] = mapped_column(sa.ForeignKey("posts.id", ondelete="CASCADE"))
    occurred_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    payload: Mapped[dict] = mapped_column(JSONB)


class PredictionDelta(Base):
    __tablename__ = "prediction_deltas"
    event_id: Mapped[str] = mapped_column(
        sa.ForeignKey("campaign_events.event_id", ondelete="CASCADE"), primary_key=True
    )
    predicted: Mapped[float]
    actual: Mapped[float]
    delta: Mapped[float]
    observed_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


class IntelligenceRun(Identified, Base):
    __tablename__ = "intelligence_runs"
    started_at: Mapped[datetime] = timestamp()
    last_sync_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    status: Mapped[str]
    stages: Mapped[list] = mapped_column(JSONB)
    sources: Mapped[dict] = mapped_column(JSONB)
    feed: Mapped[list] = mapped_column(JSONB)
