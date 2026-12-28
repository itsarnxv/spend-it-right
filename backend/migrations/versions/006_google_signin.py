"""Explicit, unique Google identity links for existing users."""

import sqlalchemy as sa
from alembic import op

revision = "006_google_signin"
down_revision = "004_campaigns_attribution"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "google_identities",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("subject", sa.String(255), nullable=False, unique=True),
    )


def downgrade():
    op.drop_table("google_identities")
