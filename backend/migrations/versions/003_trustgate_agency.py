"""TrustGate and agency workflow

Revision ID: 003_trustgate_agency
Revises: 004_intelligence
Create Date: 2026-12-25 16:02:40.137355
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "003_trustgate_agency"
down_revision = "004_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agency_engagements",
        sa.Column("agency_id", sa.Uuid(), nullable=False),
        sa.Column("brand_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("commission_rate_pct", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("negotiation_notes", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("dispute_logs_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("commission_logs_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("status IN ('PROPOSED','ACTIVE','CLOSED')", name="engagement_status"),
        sa.CheckConstraint("commission_rate_pct BETWEEN 0 AND 100", name="commission_range"),
        sa.ForeignKeyConstraint(
            ["agency_id"],
            ["agency_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["brand_id"],
            ["brand_profiles.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("brand_id", "agency_id", "campaign_id"),
    )
    op.create_table(
        "products",
        sa.Column("brand_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("manufacturer", sa.String(), nullable=True),
        sa.Column("seller_info", sa.String(), nullable=True),
        sa.Column("website_url", sa.String(), nullable=True),
        sa.Column("purchase_url", sa.String(), nullable=True),
        sa.Column("specifications_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "advertised_claims_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("sample_available", sa.Boolean(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "SUBMITTED",
                "AI_PRECHECKED",
                "HUMAN_REVIEW",
                "VERIFIED_WITH_LIMITATIONS",
                "REJECTED",
                "EXPIRED",
                name="productstatus",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("decision_notes", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "status <> 'VERIFIED_WITH_LIMITATIONS' OR (reviewer_id IS NOT NULL "
            "AND verified_at IS NOT NULL AND review_due_at IS NOT NULL "
            "AND review_due_at > verified_at)",
            name="dated_human_approval",
        ),
        sa.ForeignKeyConstraint(
            ["brand_id"],
            ["brand_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "campaign_id"),
    )
    op.create_index("ix_marketplace_current", "products", ["status", "review_due_at"], unique=False)
    op.create_table(
        "campaign_applications",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("shortlisted_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["creator_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
        ),
        sa.ForeignKeyConstraint(
            ["shortlisted_by"],
            ["agency_engagements.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", "creator_id"),
    )
    op.create_table(
        "product_evidence_documents",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column(
            "doc_type",
            sa.Enum(
                "BUSINESS_ID",
                "PRODUCT_DOC",
                "CERTIFICATION",
                "LAB_REPORT",
                "SPEC_SHEET",
                name="documenttype",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("encrypted_file", sa.LargeBinary(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", "sha256_hash"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_table(
        "product_issues",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["creator_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_product_issues_product_id"), "product_issues", ["product_id"], unique=False
    )
    op.create_table(
        "sample_shipments",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("partner_agency_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "REQUESTED",
                "APPROVED",
                "SHIPPED",
                "RECEIVED",
                "TESTED",
                name="shipmentstatus",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("tracking_number", sa.String(), nullable=True),
        sa.Column("testing_instructions", sa.String(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "status NOT IN ('SHIPPED','RECEIVED','TESTED') OR tracking_number IS NOT NULL",
            name="shipment_tracking",
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["creator_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["partner_agency_id"],
            ["agency_profiles.id"],
        ),
        sa.ForeignKeyConstraint(
            ["product_id", "campaign_id"],
            ["products.id", "products.campaign_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "product_id", "creator_id"),
        sa.UniqueConstraint("product_id", "creator_id"),
    )
    op.create_table(
        "trustgate_checks",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column(
            "check_type",
            sa.Enum(
                "BRAND_IDENTITY",
                "PRODUCT_DOCS",
                "CLAIM_EVIDENCE",
                "CERTIFICATION",
                "REVIEW_PATTERN",
                "PUBLIC_REPUTATION",
                "INDEPENDENT_TESTING",
                name="checktype",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "NOT_STARTED",
                "IN_REVIEW",
                "VERIFIED",
                "UNVERIFIED",
                "NOT_COMPLETED",
                "FAILED",
                name="checkstatus",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("ai_analysis_summary", sa.String(), nullable=False),
        sa.Column("human_reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("reviewer_notes", sa.String(), nullable=True),
        sa.Column("evidence_refs_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("verified_claims_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status <> 'VERIFIED' OR (human_reviewer_id IS NOT NULL "
            "AND jsonb_array_length(evidence_refs_json)>0)",
            name="human_check_refs",
        ),
        sa.ForeignKeyConstraint(
            ["human_reviewer_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
        ),
        sa.PrimaryKeyConstraint("product_id", "check_type"),
    )
    op.create_table(
        "creator_truth_reviews",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("sample_shipment_id", sa.Uuid(), nullable=False),
        sa.Column("matches_specs", sa.Boolean(), nullable=False),
        sa.Column("works_as_claimed", sa.Boolean(), nullable=False),
        sa.Column("strengths", sa.String(), nullable=False),
        sa.Column("weaknesses", sa.String(), nullable=False),
        sa.Column("would_recommend", sa.Boolean(), nullable=False),
        sa.Column(
            "supporting_evidence_urls", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column(
            "is_paid_promotion", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("is_paid_promotion IS FALSE", name="unpaid_truth_only"),
        sa.ForeignKeyConstraint(
            ["sample_shipment_id", "product_id", "creator_id"],
            ["sample_shipments.id", "sample_shipments.product_id", "sample_shipments.creator_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sample_shipment_id"),
    )
    op.execute("""
        CREATE FUNCTION trustgate_require_admin() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE reviewer uuid;
        BEGIN
            IF TG_TABLE_NAME = 'products' THEN
                IF NEW.status NOT IN ('VERIFIED_WITH_LIMITATIONS','REJECTED') THEN
                    RETURN NEW;
                END IF;
                reviewer := NEW.reviewer_id;
            ELSE
                IF NEW.status <> 'VERIFIED' THEN RETURN NEW; END IF;
                reviewer := NEW.human_reviewer_id;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM users WHERE id=reviewer AND role='ADMIN' AND is_active)
            THEN RAISE EXCEPTION 'Active administrator required' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$
    """)
    for table in ("products", "trustgate_checks"):
        op.execute(f"""CREATE TRIGGER review_authority BEFORE INSERT OR UPDATE ON {table}
                     FOR EACH ROW EXECUTE FUNCTION trustgate_require_admin()""")
    op.execute("""
        CREATE FUNCTION require_sample_receipt() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM 1 FROM sample_shipments WHERE id=NEW.sample_shipment_id
                AND product_id=NEW.product_id AND creator_id=NEW.creator_id
                AND status IN ('RECEIVED','TESTED') FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Receipt required' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""CREATE TRIGGER receipt_guard BEFORE INSERT OR UPDATE ON creator_truth_reviews
               FOR EACH ROW EXECUTE FUNCTION require_sample_receipt()""")


def downgrade() -> None:
    op.drop_table("creator_truth_reviews")
    op.drop_table("trustgate_checks")
    op.drop_table("sample_shipments")
    op.drop_index(op.f("ix_product_issues_product_id"), table_name="product_issues")
    op.drop_table("product_issues")
    op.drop_table("product_evidence_documents")
    op.drop_table("campaign_applications")
    op.drop_index("ix_marketplace_current", table_name="products")
    op.drop_table("products")
    op.drop_table("agency_engagements")
    op.execute("DROP FUNCTION require_sample_receipt()")
    op.execute("DROP FUNCTION trustgate_require_admin()")
