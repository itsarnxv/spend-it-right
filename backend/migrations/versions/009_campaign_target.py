"""Persist a campaign's minimum creator count, including for hindsight replay."""

import sqlalchemy as sa
from alembic import op

revision = "009_campaign_target"
down_revision = "008_trust_workspace"
branch_labels = depends_on = None


def upgrade():
    op.add_column(
        "campaigns", sa.Column("target_creators", sa.Integer(), nullable=False, server_default="4")
    )
    op.create_check_constraint(
        "campaign_creator_target", "campaigns", "target_creators BETWEEN 4 AND 500"
    )


def downgrade():
    op.drop_constraint("campaign_creator_target", "campaigns", type_="check")
    op.drop_column("campaigns", "target_creators")
