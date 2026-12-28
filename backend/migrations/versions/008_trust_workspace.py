"""Immutable TrustGate history and private product and review attachments."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "008_trust_workspace"
down_revision = "007_creator_network"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "trust_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False, index=True
        ),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("details", JSONB, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    # Preserve the recorded facts for older reviews. Do not infer earlier notes.
    op.execute("""
        INSERT INTO trust_events (id, product_id, actor_id, action, details, created_at)
        SELECT a.id, a.resource_id, a.actor_id, a.action, '{}'::jsonb, a.created_at
        FROM security_audit_logs a JOIN products p ON p.id=a.resource_id
        WHERE a.resource_type='product' AND
        (a.action LIKE 'check.%' OR a.action LIKE 'trustgate.%')
    """)
    op.execute("""
        CREATE FUNCTION protect_trust_history() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Trust history is append-only';
        END; $$
    """)
    op.execute("""
        CREATE TRIGGER trust_history_guard BEFORE UPDATE OR DELETE OR TRUNCATE ON trust_events
        FOR EACH STATEMENT EXECUTE FUNCTION protect_trust_history()
    """)
    op.create_table(
        "trust_attachments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False, index=True
        ),
        sa.Column("review_id", sa.Uuid(), sa.ForeignKey("creator_truth_reviews.id")),
        sa.Column("sha256_hash", sa.String(), nullable=False),
        sa.Column("encrypted_file", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    op.drop_table("trust_attachments")
    op.drop_table("trust_events")
    op.execute("DROP FUNCTION protect_trust_history()")
