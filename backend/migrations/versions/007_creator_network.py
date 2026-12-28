"""Public creator fields, organization ownership, consent requests and marketplace terms."""

import sqlalchemy as sa
from alembic import op

revision = "007_creator_network"
down_revision = "006_google_signin"
branch_labels = depends_on = None

PROFILE = ("display_name", "bio", "photo_url", "audience_fit", "availability")
OFFER = ("image_url", "compensation", "deliverables", "eligibility")


def upgrade():
    for table, names in (("creator_profiles", PROFILE), ("products", OFFER)):
        for name in names:
            op.add_column(table, sa.Column(name, sa.String()))
    op.add_column(
        "creator_profiles",
        sa.Column("publish_rate", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("products", sa.Column("application_deadline", sa.DateTime(timezone=True)))
    op.add_column(
        "social_accounts",
        sa.Column(
            "agency_id",
            sa.Uuid(),
            sa.ForeignKey("agency_profiles.id", ondelete="CASCADE"),
            index=True,
        ),
    )
    op.drop_constraint("one_social_owner", "social_accounts", type_="check")
    op.create_check_constraint(
        "one_social_owner", "social_accounts", "num_nonnulls(creator_id, brand_id, agency_id) = 1"
    )
    op.create_table(
        "creator_consent_requests",
        sa.Column(
            "creator_id",
            sa.Uuid(),
            sa.ForeignKey("creator_profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "grantee_org_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "scope",
            sa.Enum(
                "PRIVATE_ANALYTICS",
                "AUDIENCE_DEMOGRAPHICS",
                name="scope",
                native_enum=False,
                create_constraint=True,
            ),
            primary_key=True,
        ),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_table(
        "opportunity_declines",
        sa.Column(
            "product_id",
            sa.Uuid(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "creator_id",
            sa.Uuid(),
            sa.ForeignKey("creator_profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS(SELECT 1 FROM social_accounts WHERE agency_id IS NOT NULL)")
    ):
        raise RuntimeError("Archive agency-owned connections before downgrading")
    op.drop_table("opportunity_declines")
    op.drop_table("creator_consent_requests")
    op.drop_constraint("one_social_owner", "social_accounts", type_="check")
    op.create_check_constraint(
        "one_social_owner", "social_accounts", "(creator_id IS NULL) <> (brand_id IS NULL)"
    )
    op.drop_column("social_accounts", "agency_id")
    op.drop_column("products", "application_deadline")
    op.drop_column("creator_profiles", "publish_rate")
    for table, names in (("creator_profiles", PROFILE), ("products", OFFER)):
        for name in names:
            op.drop_column(table, name)
