"""Core relational schema. Each profile shares its user's UUID."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class Role(StrEnum):
    BRAND = "BRAND"
    INFLUENCER = "INFLUENCER"
    AGENCY = "AGENCY"
    ADMIN = "ADMIN"


class Platform(StrEnum):
    INSTAGRAM = "INSTAGRAM"
    YOUTUBE = "YOUTUBE"
    TIKTOK = "TIKTOK"
    FACEBOOK = "FACEBOOK"
    LINKEDIN = "LINKEDIN"


class Source(StrEnum):
    BENCHMARK_CSV = "BENCHMARK_CSV"
    OAUTH_VERIFIED = "OAUTH_VERIFIED"
    DEMO_SEED = "DEMO_SEED"


class Scope(StrEnum):
    PRIVATE_ANALYTICS = "PRIVATE_ANALYTICS"
    AUDIENCE_DEMOGRAPHICS = "AUDIENCE_DEMOGRAPHICS"


def choices(enum: type[StrEnum]) -> sa.Enum:
    return sa.Enum(enum, native_enum=False, create_constraint=True)


def timestamp():
    return mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())


def user_fk():
    return sa.ForeignKey("users.id", ondelete="CASCADE")


class Identified:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)


class User(Identified, Base):
    __tablename__ = "users"
    __table_args__ = (sa.CheckConstraint("email = lower(email)", name="normalized_email"),)

    email: Mapped[str] = mapped_column(sa.String(254), unique=True)
    password_hash: Mapped[str]
    role: Mapped[Role] = mapped_column(choices(Role))
    is_active: Mapped[bool] = mapped_column(server_default=sa.true())
    is_email_verified: Mapped[bool] = mapped_column(server_default=sa.false())
    preferences: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    identity_review: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    totp_secret_encrypted: Mapped[bytes | None]
    totp_enabled: Mapped[bool] = mapped_column(server_default=sa.false())
    totp_last_step: Mapped[int | None] = mapped_column(sa.BigInteger)
    totp_setup_expires_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    timezone: Mapped[str] = mapped_column(sa.String(64), server_default="UTC")
    language: Mapped[str] = mapped_column(sa.String(16), server_default="en")
    created_at: Mapped[datetime] = timestamp()
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()
    )


class UserSession(Identified, Base):
    __tablename__ = "user_sessions"
    user_id: Mapped[UUID] = mapped_column(user_fk(), index=True)
    login_ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(sa.String(512))
    created_at: Mapped[datetime] = timestamp()
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class RefreshToken(Identified, Base):
    __tablename__ = "refresh_tokens"
    session_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("user_sessions.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    created_at: Mapped[datetime] = timestamp()
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class PasswordResetToken(Identified, Base):
    __tablename__ = "password_reset_tokens"
    user_id: Mapped[UUID] = mapped_column(user_fk(), index=True)
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    created_at: Mapped[datetime] = timestamp()
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class GoogleIdentity(Base):
    __tablename__ = "google_identities"
    user_id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    subject: Mapped[str] = mapped_column(sa.String(255), unique=True)


class BrandProfile(Base):
    __tablename__ = "brand_profiles"
    id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    company: Mapped[str | None] = mapped_column(sa.String(160))
    industry: Mapped[str | None] = mapped_column(sa.String(120))
    website: Mapped[str | None] = mapped_column(sa.String(2048))


class CreatorProfile(Base):
    __tablename__ = "creator_profiles"
    __table_args__ = (
        sa.CheckConstraint("visibility IN ('PUBLIC','PRIVATE')", name="creator_visibility"),
    )
    id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    niche: Mapped[str | None] = mapped_column(sa.String(120))
    location: Mapped[str | None] = mapped_column(sa.String(120))
    languages: Mapped[list[str]] = mapped_column(ARRAY(sa.String(16)), server_default="{}")
    custom_rates: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    display_name: Mapped[str | None]
    bio: Mapped[str | None]
    photo_url: Mapped[str | None]
    audience_fit: Mapped[str | None]
    availability: Mapped[str | None]
    publish_rate: Mapped[bool] = mapped_column(server_default=sa.false())
    visibility: Mapped[str] = mapped_column(sa.String(7), server_default="PRIVATE")


class AgencyProfile(Base):
    __tablename__ = "agency_profiles"
    __table_args__ = (
        sa.CheckConstraint("commission_default BETWEEN 0 AND 100", name="commission_percent"),
    )
    id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    services: Mapped[list[str]] = mapped_column(ARRAY(sa.String(120)), server_default="{}")
    provisioned_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    employee_name: Mapped[str | None] = mapped_column(sa.String(160))
    employee_department: Mapped[str | None] = mapped_column(sa.String(120))
    commission_default: Mapped[Decimal | None] = mapped_column(sa.Numeric(5, 2))


class SocialAccount(Identified, Base):
    __tablename__ = "social_accounts"
    __table_args__ = (
        sa.CheckConstraint(
            "num_nonnulls(creator_id, brand_id, agency_id) = 1", name="one_social_owner"
        ),
        sa.UniqueConstraint("platform", "external_account_id"),
    )
    creator_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("creator_profiles.id", ondelete="CASCADE"), index=True
    )
    brand_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("brand_profiles.id", ondelete="CASCADE"), index=True
    )
    agency_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("agency_profiles.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[Platform] = mapped_column(choices(Platform))
    external_account_id: Mapped[str] = mapped_column(sa.String(255))
    display_name: Mapped[str | None]
    follower_count: Mapped[int | None] = mapped_column(sa.BigInteger)
    audience_json: Mapped[dict | None] = mapped_column(JSONB)
    token_expires_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    connected_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    next_sync_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), index=True)
    access_token_encrypted: Mapped[bytes | None]
    refresh_token_encrypted: Mapped[bytes | None]
    scopes: Mapped[list[str]] = mapped_column(ARRAY(sa.Text), server_default="{}")
    sync_status: Mapped[str] = mapped_column(sa.String(32), server_default="PENDING")
    last_synced_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class Post(Identified, Base):
    __tablename__ = "posts"
    __table_args__ = (
        sa.UniqueConstraint("data_source_type", "platform", "external_post_id"),
        sa.Index("ix_posts_source_creator_time", "data_source_type", "creator_id", "published_at"),
        sa.CheckConstraint(
            "views >= 0 AND likes >= 0 AND comments >= 0 AND shares >= 0 "
            "AND follower_count_snapshot >= 0",
            name="nonnegative_counts",
        ),
    )
    creator_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("creator_profiles.id", ondelete="CASCADE")
    )
    platform: Mapped[Platform] = mapped_column(choices(Platform))
    external_post_id: Mapped[str] = mapped_column(sa.String(255))
    social_account_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("social_accounts.id", name="fk_posts_social_account", ondelete="SET NULL"),
        index=True,
    )
    published_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), index=True)
    caption: Mapped[str | None]
    media_format: Mapped[str] = mapped_column(sa.String(40))
    views: Mapped[int | None] = mapped_column(sa.BigInteger)
    likes: Mapped[int | None] = mapped_column(sa.BigInteger)
    comments: Mapped[int | None] = mapped_column(sa.BigInteger)
    shares: Mapped[int | None] = mapped_column(sa.BigInteger)
    performance_value: Mapped[Decimal | None] = mapped_column(sa.Numeric(20, 6))
    follower_count_snapshot: Mapped[int | None] = mapped_column(sa.BigInteger)
    topic_id: Mapped[UUID | None]
    data_source_type: Mapped[Source] = mapped_column(choices(Source))


class ConsentPermission(Identified, Base):
    __tablename__ = "consent_permissions"
    __table_args__ = (
        sa.Index(
            "uq_active_consent",
            "creator_id",
            "grantee_org_id",
            "scope",
            unique=True,
            postgresql_where=sa.text("revoked_at IS NULL"),
        ),
    )
    creator_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("creator_profiles.id", ondelete="CASCADE")
    )
    grantee_org_id: Mapped[UUID] = mapped_column(user_fk(), index=True)
    scope: Mapped[Scope] = mapped_column(choices(Scope))
    granted_at: Mapped[datetime] = timestamp()
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class ConsentRequest(Base):
    __tablename__ = "creator_consent_requests"
    creator_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("creator_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    grantee_org_id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    scope: Mapped[Scope] = mapped_column(choices(Scope), primary_key=True)
    requested_at: Mapped[datetime] = timestamp()


class SecurityAuditLog(Identified, Base):
    __tablename__ = "security_audit_logs"
    actor_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(sa.String(80))
    resource_type: Mapped[str] = mapped_column(sa.String(60))
    resource_id: Mapped[UUID | None]
    metadata_json: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = timestamp()


class ServiceRequest(Identified, Base):
    __tablename__ = "service_requests"
    user_id: Mapped[UUID] = mapped_column(user_fk())
    kind: Mapped[str]
    message: Mapped[str]
    created_at: Mapped[datetime] = timestamp()
    resolved_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class TeamInvite(Identified, Base):
    __tablename__ = "team_invites"
    __table_args__ = (sa.UniqueConstraint("owner_id", "member_id"),)
    owner_id: Mapped[UUID] = mapped_column(user_fk())
    member_id: Mapped[UUID] = mapped_column(user_fk())
    access: Mapped[str]
    accepted: Mapped[bool] = mapped_column(server_default=sa.false())
