"""Separate internal employees from legacy agencies and recover product submitters."""

import sqlalchemy as sa
from alembic import op

revision = "011_internal_verifiers"
down_revision = "010_operations"
branch_labels = depends_on = None


def upgrade():
    op.add_column("agency_profiles", sa.Column("provisioned_at", sa.DateTime(timezone=True)))
    op.add_column("agency_profiles", sa.Column("employee_name", sa.String(160)))
    op.add_column("agency_profiles", sa.Column("employee_department", sa.String(120)))
    op.add_column(
        "products",
        sa.Column(
            "submitted_by_user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
    )
    # Backfill metadata without revalidating past decisions against today's active users.
    op.execute("ALTER TABLE products DISABLE TRIGGER review_authority")
    op.execute("""
        UPDATE products p SET submitted_by_user_id = e.actor_id
        FROM trust_events e JOIN users u ON u.id = e.actor_id
        WHERE e.product_id = p.id AND e.action = 'trustgate.submitted'
    """)
    op.execute("ALTER TABLE products ENABLE TRIGGER review_authority")
    # Only the marked, locally seeded identity can be upgraded without new provisioning.
    op.execute("""
        UPDATE agency_profiles p SET provisioned_at = a.created_at,
            employee_name = 'Circuit Creative', employee_department = 'Product verification'
        FROM users u JOIN security_audit_logs a ON a.resource_id = u.id
        WHERE current_database() = 'spend_it_right_demo'
          AND u.id = p.id AND u.role = 'AGENCY' AND u.email = 'agency.demo@spenditright.example'
          AND a.action = 'demo.provisioned' AND a.resource_type = 'user'
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION trustgate_require_admin() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE reviewer uuid; owning_brand uuid; submitter uuid; target uuid;
        BEGIN
            IF TG_TABLE_NAME = 'products' THEN
                IF NEW.status NOT IN ('VERIFIED_WITH_LIMITATIONS','REJECTED') THEN
                    RETURN NEW;
                END IF;
                reviewer := NEW.reviewer_id;
                owning_brand := NEW.brand_id;
                submitter := NEW.submitted_by_user_id;
                target := NEW.id;
            ELSE
                reviewer := NEW.human_reviewer_id;
                IF reviewer IS NULL AND NEW.status <> 'VERIFIED' THEN RETURN NEW; END IF;
                target := NEW.product_id;
                SELECT brand_id, submitted_by_user_id INTO owning_brand, submitter
                    FROM products WHERE id = target;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM users u LEFT JOIN agency_profiles a ON a.id=u.id
                WHERE u.id=reviewer AND u.is_active AND
                    (u.role='ADMIN' OR (u.role='AGENCY' AND a.provisioned_at IS NOT NULL))
            ) THEN RAISE EXCEPTION 'Active internal reviewer required' USING ERRCODE='23514';
            END IF;
            IF reviewer = owning_brand OR reviewer = submitter OR EXISTS (
                SELECT 1 FROM team_invites t WHERE t.owner_id=owning_brand
                    AND t.member_id=reviewer AND t.accepted
            ) OR EXISTS (
                SELECT 1 FROM product_evidence_documents d WHERE d.product_id=target
                    AND d.uploaded_by=reviewer
            ) THEN RAISE EXCEPTION 'Reviewer conflict of interest' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$
    """)


def downgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION trustgate_require_admin() RETURNS trigger LANGUAGE plpgsql AS $$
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
    op.drop_column("products", "submitted_by_user_id")
    for field in ("employee_department", "employee_name", "provisioned_at"):
        op.drop_column("agency_profiles", field)
