"""Scheduled creator sync. No transaction is held during upstream network requests."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app import connectors
from backend.app.config import EncryptionSettings, Settings
from backend.app.connectors import PROVIDERS, ConnectorError, SocialSettings
from backend.app.models import Platform, Post, SocialAccount, Source, User
from backend.app.models.scoping import scoped_session
from backend.app.models.social import SocialSyncRun
from backend.app.services.social import read_tokens, store_tokens


def active():
    return (
        select(SocialAccount)
        .join(
            User,
            User.id
            == func.coalesce(
                SocialAccount.creator_id, SocialAccount.brand_id, SocialAccount.agency_id
            ),
        )
        .where(
            User.is_active,
            SocialAccount.revoked_at.is_(None),
            SocialAccount.access_token_encrypted.is_not(None),
        )
    )


async def write_media(db, account, items):
    observed = {item.id: item for item in items}
    if not observed:
        return 0
    rows = await db.scalars(
        select(Post).where(
            Post.platform == account.platform,
            Post.data_source_type == Source.OAUTH_VERIFIED,
            Post.external_post_id.in_(observed),
        )
    )
    existing = {p.external_post_id: p for p in rows}
    for key, item in observed.items():
        post = existing.get(key)
        if post is None:
            post = Post(
                platform=account.platform,
                external_post_id=key,
                creator_id=account.creator_id,
                social_account_id=account.id,
                data_source_type=Source.OAUTH_VERIFIED,
            )
            db.add(post)
        elif post.creator_id != account.creator_id or post.social_account_id not in (
            None,
            account.id,
        ):
            raise ConnectorError("IDENTITY_CONFLICT")
        post.social_account_id = account.id
        for name, value in item.model_dump(exclude={"id"}).items():
            setattr(post, name, value)
        # Views and likes have different units. Never substitute one for the other.
        post.performance_value = item.views
    return len(observed)


async def sync_account(engine, account_id, config, keys):
    async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
        row = await db.scalar(active().where(SocialAccount.id == account_id))
        if not row:
            return "SKIPPED"
        guard = (
            active()
            .where(SocialAccount.id == account_id, SocialAccount.connected_at == row.connected_at)
            .with_for_update(of=SocialAccount)
        )
        await db.commit()
        try:
            async with connectors.social_client() as client:
                provider = PROVIDERS[row.platform](config, client)
                provider.require_ready()
                creds = read_tokens(row, keys)
                # Instagram long-lived tokens must be refreshed before they expire.
                margin = (
                    timedelta(days=2)
                    if row.platform == Platform.INSTAGRAM
                    else timedelta(minutes=10)
                )
                if creds.expires and creds.expires <= datetime.now(UTC) + margin:
                    creds = await provider.refresh_token(creds)
                    locked = await db.scalar(guard.execution_options(populate_existing=True))
                    if not locked:
                        return "SKIPPED"
                    store_tokens(locked, creds, keys)
                    await db.commit()
                profile = await provider.fetch_profile(creds.access)
                if profile.id != row.external_account_id:
                    raise ConnectorError("IDENTITY_CONFLICT")
                result = await provider.fetch_recent_media_insights(creds.access, profile)
            # Disconnect and reauthorization win over late upstream responses.
            locked = await db.scalar(guard.execution_options(populate_existing=True))
            if not locked:
                return "SKIPPED"
            # Organization-owned media must never become creator posts.
            size = await write_media(db, locked, result.media) if locked.creator_id else 0
            locked.display_name = profile.name
            locked.follower_count = profile.followers
            locked.audience_json = {"segments": result.audience} if result.audience else None
            locked.last_synced_at = datetime.now(UTC)
            locked.next_sync_at = locked.last_synced_at + timedelta(hours=6)
            locked.sync_status = "SYNCED"
            db.add(
                SocialSyncRun(
                    account_id=account_id,
                    status="PARTIAL" if result.restriction else "SYNCED",
                    post_count=size,
                    restriction=result.restriction,
                )
            )
            await db.commit()
            return "PARTIAL" if result.restriction else "SYNCED"
        except Exception as exc:
            status = exc.status if isinstance(exc, ConnectorError) else "FAILED"
            await db.rollback()
            locked = await db.scalar(guard.execution_options(populate_existing=True))
            if not locked:
                return "SKIPPED"
            locked.sync_status = status
            locked.audience_json = None
            locked.next_sync_at = datetime.now(UTC) + timedelta(
                minutes=60 if status == "RATE_LIMITED" else 30
            )
            db.add(SocialSyncRun(account_id=account_id, status=status, restriction=status))
            await db.commit()
            return status


async def social_sync(ctx, account_id: str):
    engine = create_async_engine(Settings().database_url, hide_parameters=True)
    try:
        return await sync_account(engine, UUID(account_id), SocialSettings(), EncryptionSettings())
    finally:
        await engine.dispose()


async def schedule_social_sync(ctx):
    engine = create_async_engine(Settings().database_url, hide_parameters=True)
    try:
        async with scoped_session(engine, Source.OAUTH_VERIFIED) as db:
            ids = list(
                await db.scalars(
                    active()
                    .with_only_columns(SocialAccount.id)
                    .select_from(SocialAccount)
                    .where(
                        or_(
                            SocialAccount.next_sync_at.is_(None),
                            SocialAccount.next_sync_at <= datetime.now(UTC),
                        )
                    )
                    .order_by(SocialAccount.next_sync_at.asc().nullsfirst())
                    .limit(500)
                )
            )
        for key in ids:
            await ctx["redis"].enqueue_job(
                "social_sync", str(key), _queue_name="sir:infra:jobs", _job_id=f"social-sync:{key}"
            )
        return len(ids)
    finally:
        await engine.dispose()
