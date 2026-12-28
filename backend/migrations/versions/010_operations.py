"""Personal preferences, human identity review, support and team invitations."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "010_operations"
down_revision = "009_campaign_target"
branch_labels = depends_on = None


def owner(name):
    return sa.Column(name, sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade():
    for field in ("preferences", "identity_review"):
        op.add_column("users", sa.Column(field, JSONB, nullable=False, server_default="{}"))
    op.create_table(
        "service_requests",
        sa.Column("id", sa.UUID(), primary_key=True),
        owner("user_id"),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("message", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "team_invites",
        sa.Column("id", sa.UUID(), primary_key=True),
        owner("owner_id"),
        owner("member_id"),
        sa.Column("access", sa.String(), nullable=False),
        sa.Column("accepted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("owner_id", "member_id"),
    )


def downgrade():
    op.drop_table("team_invites")
    op.drop_table("service_requests")
    op.drop_column("users", "identity_review")
    op.drop_column("users", "preferences")
