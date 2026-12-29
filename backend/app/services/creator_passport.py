"""Read current permissions for every request. Never borrow an offline creator identity."""

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median, pstdev
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import AwareDatetime, ValidationError
from sqlalchemy import case, select
from sqlalchemy.orm import load_only, with_expression
from starlette.concurrency import run_in_threadpool

from backend.app.models import (
    ConsentPermission,
    CreatorProfile,
    Platform,
    Post,
    Role,
    Scope,
    SocialAccount,
    Source,
    User,
)
from backend.app.models.intelligence import CampaignEvent
from backend.app.services import showcase
from ml_engine.agents.influencer_intel.schemas import Forecast

LIVE = Path(__file__).resolve().parents[3] / "artifacts" / "influencer_intel" / "oauth_verified"


class LiveForecast(Forecast):
    data_source_type: Literal["OAUTH_VERIFIED"]
    model: Literal["CatBoost-CQR"]
    target_coverage: Literal[0.8]
    metric: Literal["views", "likes"]
    as_of: AwareDatetime
    account_id: UUID
    last_post_id: UUID


def read_forecast(creator_id, accounts, latest, now):
    """Only a trusted, read-only publisher of source-matched Agent 2 output can supply this."""
    candidates = []
    for account in accounts:
        if account.id not in latest or "read_insights" not in account.scopes:
            continue
        try:
            row = LiveForecast.model_validate_json((LIVE / f"{account.id}.json").read_bytes())
        except (OSError, ValidationError):
            continue
        post = latest[account.id]
        if (
            row.creator_id == str(creator_id)
            and row.account_id == account.id
            and row.last_post_id == post.id
            and post.published_at <= row.as_of <= now
            and account.connected_at <= row.as_of
            and account.last_synced_at <= row.as_of
        ):
            candidates.append(row)
    return max(candidates, key=lambda r: r.as_of, default=None)


def performance(posts):
    values = [p.views for p in posts if p.views is not None]
    recent = values[-10:]
    prior = values[-20:-10]

    def spread(series):
        return round(pstdev(series), 2) if len(series) >= 2 else None

    return {
        "observations": len(values),
        "median_views": median(values) if values else None,
        "recent_median_views": median(recent) if recent else None,
        "previous_median_views": median(prior) if prior else None,
        "recent_stddev_views": spread(recent),
        "previous_stddev_views": spread(prior),
    }


async def passport(db, creator_id, viewer):
    creator = await db.scalar(
        select(CreatorProfile)
        .join(User, User.id == CreatorProfile.id)
        .where(CreatorProfile.id == creator_id, User.is_active, User.role == Role.INFLUENCER)
    )
    if not creator:
        raise HTTPException(404, "Creator unavailable")
    now = datetime.now(UTC)
    scopes = set()
    if viewer.id == creator_id:
        scopes = set(Scope)
    elif viewer.role in (Role.BRAND, Role.AGENCY):
        scopes = set(
            await db.scalars(
                select(ConsentPermission.scope).where(
                    ConsentPermission.creator_id == creator_id,
                    ConsentPermission.grantee_org_id == viewer.id,
                    ConsentPermission.granted_at <= now,
                    ConsentPermission.revoked_at.is_(None),
                )
            )
        )
    if creator.visibility != "PUBLIC" and not scopes:
        raise HTTPException(404, "Creator unavailable")
    source = db.sync_session.post_source
    demo = source == Source.DEMO_SEED
    account_fields = [
        SocialAccount.id,
        SocialAccount.platform,
        SocialAccount.display_name,
        SocialAccount.last_synced_at,
        SocialAccount.connected_at,
        SocialAccount.sync_status,
        SocialAccount.follower_count,
        SocialAccount.scopes,
    ]
    if Scope.AUDIENCE_DEMOGRAPHICS in scopes or (demo and Scope.PRIVATE_ANALYTICS in scopes):
        account_fields.append(SocialAccount.audience_json)
    accounts = list(
        await db.scalars(
            select(SocialAccount)
            .options(load_only(*account_fields, raiseload=True))
            .where(
                SocialAccount.creator_id == creator_id,
                SocialAccount.revoked_at.is_(None),
                SocialAccount.connected_at.is_not(None),
                showcase.credential(db),
                SocialAccount.sync_status.in_(["CONNECTED", "SYNCED", "RATE_LIMITED", "FAILED"]),
            )
            .order_by(SocialAccount.platform, SocialAccount.id)
        )
    )
    active = {a.id: a for a in accounts if a.last_synced_at and a.last_synced_at >= a.connected_at}
    eligible = [
        a
        for a in active.values()
        if Scope.PRIVATE_ANALYTICS in scopes
        and "read_insights" in a.scopes
        and a.sync_status == "SYNCED"
    ]
    permitted = {a.id for a in eligible}
    private = Post.social_account_id.in_(permitted)
    # Only public YouTube view counts may contribute to the public summary.
    fields = [
        with_expression(
            Post.views, case((private | (Post.platform == Platform.YOUTUBE), Post.views))
        )
    ]
    fields.extend(
        with_expression(metric, case((private, metric)))
        for metric in (Post.likes, Post.comments, Post.shares)
    )
    posts = list(
        await db.scalars(
            select(Post)
            .options(
                load_only(
                    Post.id,
                    Post.social_account_id,
                    Post.platform,
                    Post.topic_id,
                    Post.published_at,
                    raiseload=True,
                ),
                *fields,
            )
            .where(
                Post.creator_id == creator_id,
                Post.data_source_type == source,
                (Post.social_account_id.is_(None) | Post.social_account_id.in_(active))
                if demo
                else Post.social_account_id.in_(active),
                Post.published_at <= now,
            )
            .order_by(Post.published_at, Post.id)
        )
    )
    topics = Counter()
    latest = {}
    groups = defaultdict(list)
    for p in posts:
        if not demo and p.platform != active[p.social_account_id].platform:
            continue
        latest[p.social_account_id] = p
        groups[p.platform].append(p)
        if p.topic_id:
            topics[str(p.topic_id)] += 1
    campaigns = set()
    collaborators = set()
    for payload in await db.scalars(
        select(CampaignEvent.payload)
        .join(Post, Post.id == CampaignEvent.post_id)
        .where(
            Post.creator_id == creator_id,
            Post.social_account_id.in_(active),
            Post.data_source_type == source,
            CampaignEvent.occurred_at <= now,
        )
    ):
        if payload.get("original") and payload.get("brand_id") and payload.get("campaign_id"):
            campaigns.add((payload["brand_id"], payload["campaign_id"]))
            collaborators.add(payload["brand_id"])
    fresh = max((a.last_synced_at for a in active.values()), default=None)
    # Public reach is comparable across networks only when a follower count was supplied.
    reach = defaultdict(list)
    for a in accounts:
        if a.follower_count is not None:
            reach[a.platform].append(a.follower_count)
    strongest = max(reach, key=lambda p: max(reach[p]), default=None)
    confidence = "UNAVAILABLE"
    if fresh:
        confidence = "LOW"
        if all(
            a.sync_status == "SYNCED"
            and a.last_synced_at
            and now - a.last_synced_at <= timedelta(days=1)
            for a in accounts
        ):
            confidence = "HIGH" if len(posts) >= 20 else "MEDIUM"
    result = {
        "creator_id": creator_id,
        "name": creator.display_name
        or next((a.display_name for a in accounts if a.display_name), None),
        "photo_url": creator.photo_url,
        "niche": creator.niche,
        "has_private_consent": Scope.AUDIENCE_DEMOGRAPHICS in scopes,
        "has_analytics_consent": Scope.PRIVATE_ANALYTICS in scopes,
        "data_source_type": source,
        "accounts": [
            {
                "platform": a.platform,
                "display_name": a.display_name,
                "last_synced_at": a.last_synced_at,
            }
            for a in accounts
        ],
        "strongest_platform": strongest,
        "strength_basis": "largest reported account follower count",
        "topic_expertise": [{"topic_id": k, "posts": n} for k, n in topics.most_common(10)],
        "collaboration_history": {"campaigns": len(campaigns), "brands": len(collaborators)},
        "last_synced_at": fresh,
        "confidence_level": confidence,
        "public_activity": [
            {
                "platform": k,
                "post_count": len(v),
                "performance": performance(v) if k == Platform.YOUTUBE else None,
            }
            for k, v in groups.items()
        ],
    }
    if Scope.PRIVATE_ANALYTICS in scopes:
        result["private_analytics"] = [
            {
                "platform": k,
                "performance": performance(samples),
                "history": [
                    {
                        "published_at": p.published_at,
                        "views": p.views,
                        "likes": p.likes,
                        "comments": p.comments,
                        "shares": p.shares,
                    }
                    for p in samples[-50:]
                ],
            }
            for k, v in groups.items()
            if (samples := [p for p in v if p.social_account_id in permitted])
        ]
        result["influencer_intel"] = (
            next(
                (
                    {
                        **a.audience_json["showcase"]["forecast"],
                        "target_coverage": 0.8,
                        "metric": "views",
                        "data_source_type": source,
                        "as_of": a.audience_json["showcase"]["as_of"],
                    }
                    for a in eligible
                    if a.platform == Platform.YOUTUBE and (a.audience_json or {}).get("showcase")
                ),
                None,
            )
            if demo
            else await run_in_threadpool(read_forecast, creator_id, eligible, latest, now)
        )
    if Scope.AUDIENCE_DEMOGRAPHICS in scopes:
        result["audience_insights"] = [
            {
                "platform": a.platform,
                "display_name": a.display_name,
                "segments": a.audience_json["segments"],
            }
            for a in active.values()
            if a.audience_json and a.sync_status == "SYNCED" and "read_insights" in a.scopes
        ]
    return result
