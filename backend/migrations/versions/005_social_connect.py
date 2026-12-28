"""Social account synchronization and provenance

Revision ID: 005_social_connect
Revises: 003_trustgate_agency
Create Date: 2026-12-25 16:13:59.388822
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "005_social_connect"
down_revision = "003_trustgate_agency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "social_sync_runs",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("post_count", sa.Integer(), nullable=True),
        sa.Column("restriction", sa.String(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["social_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_social_sync_runs_account_id"), "social_sync_runs", ["account_id"], unique=False
    )
    op.add_column("posts", sa.Column("social_account_id", sa.Uuid(), nullable=True))
    op.create_index(
        op.f("ix_posts_social_account_id"), "posts", ["social_account_id"], unique=False
    )
    op.create_foreign_key(
        "fk_posts_social_account",
        "posts",
        "social_accounts",
        ["social_account_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("social_accounts", sa.Column("display_name", sa.String(), nullable=True))
    op.add_column("social_accounts", sa.Column("follower_count", sa.BigInteger(), nullable=True))
    op.add_column(
        "social_accounts",
        sa.Column("audience_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "social_accounts", sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "social_accounts", sa.Column("connected_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "social_accounts", sa.Column("next_sync_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        op.f("ix_social_accounts_next_sync_at"), "social_accounts", ["next_sync_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_social_accounts_next_sync_at"), table_name="social_accounts")
    op.drop_column("social_accounts", "next_sync_at")
    op.drop_column("social_accounts", "connected_at")
    op.drop_column("social_accounts", "token_expires_at")
    op.drop_column("social_accounts", "audience_json")
    op.drop_column("social_accounts", "follower_count")
    op.drop_column("social_accounts", "display_name")
    op.drop_constraint("fk_posts_social_account", "posts", type_="foreignkey")
    op.drop_index(op.f("ix_posts_social_account_id"), table_name="posts")
    op.drop_column("posts", "social_account_id")
    op.drop_index(op.f("ix_social_sync_runs_account_id"), table_name="social_sync_runs")
    op.drop_table("social_sync_runs")
