"""Products, human review records and campaign operations, separate from social posts."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base
from backend.app.models import Identified, choices, timestamp


class ProductStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    AI_PRECHECKED = "AI_PRECHECKED"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    VERIFIED_WITH_LIMITATIONS = "VERIFIED_WITH_LIMITATIONS"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class DocumentType(StrEnum):
    BUSINESS_ID = "BUSINESS_ID"
    PRODUCT_DOC = "PRODUCT_DOC"
    CERTIFICATION = "CERTIFICATION"
    LAB_REPORT = "LAB_REPORT"
    SPEC_SHEET = "SPEC_SHEET"


class CheckType(StrEnum):
    BRAND_IDENTITY = "BRAND_IDENTITY"
    PRODUCT_DOCS = "PRODUCT_DOCS"
    CLAIM_EVIDENCE = "CLAIM_EVIDENCE"
    CERTIFICATION = "CERTIFICATION"
    REVIEW_PATTERN = "REVIEW_PATTERN"
    PUBLIC_REPUTATION = "PUBLIC_REPUTATION"
    INDEPENDENT_TESTING = "INDEPENDENT_TESTING"


class CheckStatus(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    IN_REVIEW = "IN_REVIEW"
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    NOT_COMPLETED = "NOT_COMPLETED"
    FAILED = "FAILED"


class ShipmentStatus(StrEnum):
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    SHIPPED = "SHIPPED"
    RECEIVED = "RECEIVED"
    TESTED = "TESTED"


class AgencyEngagement(Identified, Base):
    __tablename__ = "agency_engagements"
    __table_args__ = (
        sa.UniqueConstraint("brand_id", "agency_id", "campaign_id"),
        sa.CheckConstraint("commission_rate_pct BETWEEN 0 AND 100", name="commission_range"),
        sa.CheckConstraint("status IN ('PROPOSED','ACTIVE','CLOSED')", name="engagement_status"),
    )
    agency_id: Mapped[UUID] = mapped_column(sa.ForeignKey("agency_profiles.id"))
    brand_id: Mapped[UUID] = mapped_column(sa.ForeignKey("brand_profiles.id"))
    campaign_id: Mapped[str]
    commission_rate_pct: Mapped[Decimal] = mapped_column(sa.Numeric(5, 2))
    negotiation_notes: Mapped[str | None]
    status: Mapped[str]
    dispute_logs_json: Mapped[list] = mapped_column(JSONB, default=list)
    commission_logs_json: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = timestamp()


class Product(Identified, Base):
    __tablename__ = "products"
    __table_args__ = (
        sa.CheckConstraint(
            "status <> 'VERIFIED_WITH_LIMITATIONS' OR (reviewer_id IS NOT NULL "
            "AND verified_at IS NOT NULL AND review_due_at IS NOT NULL "
            "AND review_due_at > verified_at)",
            name="dated_human_approval",
        ),
        sa.Index("ix_marketplace_current", "status", "review_due_at"),
        sa.UniqueConstraint("id", "campaign_id"),
    )
    brand_id: Mapped[UUID] = mapped_column(sa.ForeignKey("brand_profiles.id"))
    submitted_by_user_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    campaign_id: Mapped[str]
    name: Mapped[str]
    category: Mapped[str]
    description: Mapped[str]
    manufacturer: Mapped[str | None]
    seller_info: Mapped[str | None]
    website_url: Mapped[str | None]
    purchase_url: Mapped[str | None]
    specifications_json: Mapped[dict] = mapped_column(JSONB)
    advertised_claims_json: Mapped[list] = mapped_column(JSONB)
    sample_available: Mapped[bool]
    image_url: Mapped[str | None]
    compensation: Mapped[str | None]
    deliverables: Mapped[str | None]
    eligibility: Mapped[str | None]
    application_deadline: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    status: Mapped[ProductStatus] = mapped_column(choices(ProductStatus))
    verified_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    review_due_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    reviewer_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("users.id"))
    decision_notes: Mapped[str | None]
    created_at: Mapped[datetime] = timestamp()


class ProductEvidenceDocument(Identified, Base):
    __tablename__ = "product_evidence_documents"
    __table_args__ = (sa.UniqueConstraint("product_id", "sha256_hash"),)
    product_id: Mapped[UUID] = mapped_column(sa.ForeignKey("products.id"))
    doc_type: Mapped[DocumentType] = mapped_column(choices(DocumentType))
    storage_key: Mapped[str] = mapped_column(unique=True)
    uploaded_by: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id"))
    sha256_hash: Mapped[str] = mapped_column(sa.String(64))
    encrypted_file: Mapped[bytes] = mapped_column(deferred=True)


class TrustEvent(Identified, Base):
    __tablename__ = "trust_events"
    product_id: Mapped[UUID] = mapped_column(sa.ForeignKey("products.id"), index=True)
    actor_id: Mapped[UUID | None]
    action: Mapped[str]
    details: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = timestamp()


class TrustAttachment(Identified, Base):
    """A photo or private review attachment, never a credential for a check."""

    __tablename__ = "trust_attachments"
    product_id: Mapped[UUID] = mapped_column(sa.ForeignKey("products.id"), index=True)
    review_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("creator_truth_reviews.id"))
    sha256_hash: Mapped[str]
    encrypted_file: Mapped[bytes] = mapped_column(deferred=True)


class TrustGateCheck(Base):
    __tablename__ = "trustgate_checks"
    __table_args__ = (
        sa.CheckConstraint(
            "status <> 'VERIFIED' OR (human_reviewer_id IS NOT NULL "
            "AND jsonb_array_length(evidence_refs_json)>0)",
            name="human_check_refs",
        ),
    )
    product_id: Mapped[UUID] = mapped_column(sa.ForeignKey("products.id"), primary_key=True)
    check_type: Mapped[CheckType] = mapped_column(choices(CheckType), primary_key=True)
    status: Mapped[CheckStatus] = mapped_column(choices(CheckStatus))
    ai_analysis_summary: Mapped[str]
    human_reviewer_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("users.id"))
    reviewer_notes: Mapped[str | None]
    evidence_refs_json: Mapped[list] = mapped_column(JSONB, default=list)
    verified_claims_json: Mapped[list] = mapped_column(JSONB, default=list)
    updated_at: Mapped[datetime] = timestamp()


class OpportunityDecline(Base):
    __tablename__ = "opportunity_declines"
    product_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    creator_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("creator_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = timestamp()


class Application(Identified, Base):
    __tablename__ = "campaign_applications"
    __table_args__ = (sa.UniqueConstraint("product_id", "creator_id"),)
    product_id: Mapped[UUID] = mapped_column(sa.ForeignKey("products.id"))
    creator_id: Mapped[UUID] = mapped_column(sa.ForeignKey("creator_profiles.id"))
    shortlisted_by: Mapped[UUID | None] = mapped_column(sa.ForeignKey("agency_engagements.id"))
    created_at: Mapped[datetime] = timestamp()


class SampleShipment(Identified, Base):
    __tablename__ = "sample_shipments"
    __table_args__ = (
        sa.UniqueConstraint("product_id", "creator_id"),
        sa.UniqueConstraint("id", "product_id", "creator_id"),
        sa.ForeignKeyConstraint(
            ["product_id", "campaign_id"], ["products.id", "products.campaign_id"]
        ),
        sa.CheckConstraint(
            "status NOT IN ('SHIPPED','RECEIVED','TESTED') OR tracking_number IS NOT NULL",
            name="shipment_tracking",
        ),
    )
    product_id: Mapped[UUID]
    campaign_id: Mapped[str]
    creator_id: Mapped[UUID] = mapped_column(sa.ForeignKey("creator_profiles.id"))
    partner_agency_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("agency_profiles.id"))
    status: Mapped[ShipmentStatus] = mapped_column(choices(ShipmentStatus))
    tracking_number: Mapped[str | None]
    testing_instructions: Mapped[str | None]


class CreatorTruthReview(Identified, Base):
    __tablename__ = "creator_truth_reviews"
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["sample_shipment_id", "product_id", "creator_id"],
            ["sample_shipments.id", "sample_shipments.product_id", "sample_shipments.creator_id"],
        ),
        sa.CheckConstraint("is_paid_promotion IS FALSE", name="unpaid_truth_only"),
    )
    product_id: Mapped[UUID]
    creator_id: Mapped[UUID]
    sample_shipment_id: Mapped[UUID] = mapped_column(unique=True)
    matches_specs: Mapped[bool]
    works_as_claimed: Mapped[bool]
    strengths: Mapped[str]
    weaknesses: Mapped[str]
    would_recommend: Mapped[bool]
    supporting_evidence_urls: Mapped[list] = mapped_column(JSONB)
    is_paid_promotion: Mapped[bool] = mapped_column(server_default=sa.false())
    created_at: Mapped[datetime] = timestamp()


class ProductIssue(Identified, Base):
    __tablename__ = "product_issues"
    product_id: Mapped[UUID] = mapped_column(sa.ForeignKey("products.id"), index=True)
    creator_id: Mapped[UUID] = mapped_column(sa.ForeignKey("creator_profiles.id"))
    description: Mapped[str]
    created_at: Mapped[datetime] = timestamp()
