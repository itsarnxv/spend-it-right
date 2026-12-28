"""Immutable planner recommendations and explicit owner approvals."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "003_planner_approvals"
down_revision = "002_benchmark_snapshots"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "planner_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("snapshot", JSONB, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("id", "owner_id"),
    )
    op.create_index("ix_planner_plans_owner_id", "planner_plans", ["owner_id"])
    op.create_table(
        "plan_approvals",
        sa.Column("plan_id", sa.Uuid(), primary_key=True),
        sa.Column("approver_id", sa.Uuid(), nullable=False),
        sa.Column(
            "approved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("snapshot", JSONB, nullable=False),
        sa.ForeignKeyConstraint(
            ["plan_id", "approver_id"], ["planner_plans.id", "planner_plans.owner_id"]
        ),
    )
    op.execute("""
        CREATE FUNCTION guard_planner_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP <> 'INSERT' THEN
            RAISE EXCEPTION 'Planner records are immutable';
          END IF;
          IF NOT EXISTS (
              SELECT 1 FROM planner_plans
              WHERE id = NEW.plan_id AND owner_id = NEW.approver_id AND snapshot = NEW.snapshot
          ) THEN
            RAISE EXCEPTION 'Approval must match original owner and plan';
          END IF;
          NEW.approved_at := clock_timestamp();
          RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER freeze_plan BEFORE UPDATE OR DELETE ON planner_plans
        FOR EACH ROW EXECUTE FUNCTION guard_planner_snapshot()
    """)
    op.execute("""
        CREATE TRIGGER verify_approval BEFORE INSERT OR UPDATE OR DELETE ON plan_approvals
        FOR EACH ROW EXECUTE FUNCTION guard_planner_snapshot()
    """)


def downgrade():
    op.drop_table("plan_approvals")
    op.drop_table("planner_plans")
    op.execute("DROP FUNCTION guard_planner_snapshot()")
