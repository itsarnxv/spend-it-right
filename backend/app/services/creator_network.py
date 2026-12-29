"""Public identity and observed history. No forecasts, demographic records or tokens here."""

from collections import defaultdict
from datetime import UTC, datetime
from statistics import mean, pstdev
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, any_, case, exists, func, or_, select

from backend.app.models import ConsentPermission, Platform, Post, Role, Scope, Source, User
from backend.app.models import CreatorProfile as C
from backend.app.models import SocialAccount as A
from backend.app.models.intelligence import CampaignEvent
from backend.app.services import showcase
from ml_engine.counterfactual.engine import timeline


class Search(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_max_length=120, allow_inf_nan=False
    )
    q: str = ""
    niche: str = ""
    location: str = ""
    language: str = ""
    audience_fit: str = ""
    platform: Platform | None = None
    follower_tier: Literal["NANO", "MICRO", "MID", "MACRO", "MEGA"] | None = None
    pricing_tier: Literal["UNDER_12000", "12000_39999", "40000_119999", "120000_PLUS"] | None = None
    min_engagement: float | None = Field(default=None, ge=0)
    min_avg_views: int | None = Field(default=None, ge=0, le=10**15)
    consistency: Literal["CONSISTENT", "GROWING", "VOLATILE"] | None = None
    sort: Literal["name", "followers", "avg_views", "rate_inr", "engagement_rate"] = "name"
    direction: Literal["asc", "desc"] = "asc"
    limit: int = Field(default=100, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10**7)


def connected(db):
    return and_(
        A.revoked_at.is_(None),
        A.connected_at.is_not(None),
        showcase.credential(db, A),
        A.sync_status.in_(["CONNECTED", "SYNCED", "RATE_LIMITED", "FAILED"]),
    )


def post_join(db):
    return and_(
        Post.social_account_id == A.id,
        Post.creator_id == A.creator_id,
        Post.platform == A.platform,
        Post.data_source_type
        == (db.sync_session.post_source if db is not None else Source.OAUTH_VERIFIED),
        Post.published_at <= func.now(),
        A.last_synced_at >= A.connected_at,
    )


def permission(viewer, scope=None):
    return (
        exists()
        .where(
            ConsentPermission.creator_id == C.id,
            ConsentPermission.grantee_org_id == viewer.id,
            ConsentPermission.revoked_at.is_(None),
            ConsentPermission.granted_at <= func.now(),
            ConsentPermission.scope == scope if scope else True,
        )
        .correlate(C)
    )


def directory(viewer, filters, creator_id=None, db=None):
    # Public video counts only. Engagement is separately gated for discovery.
    f = filters
    account = select(
        A.creator_id,
        func.max(A.follower_count).label("followers"),
        func.min(A.display_name).label("handle"),
        func.array_agg(A.platform.distinct()).label("platforms"),
    ).where(connected(db))
    if f.platform:
        account = account.where(A.platform == f.platform)
    accounts = account.group_by(A.creator_id).subquery()
    observations = (
        select(
            A.creator_id,
            Post.views,
            Post.likes,
            Post.comments,
            A.sync_status,
            A.scopes,
            func.row_number()
            .over(partition_by=A.creator_id, order_by=[Post.published_at.desc(), Post.id])
            .label("rank"),
        )
        .join_from(A, Post, post_join(db))
        .where(connected(db), Post.platform == Platform.YOUTUBE, Post.views.is_not(None))
    )
    if f.platform:
        observations = observations.where(A.platform == f.platform)
    if creator_id:
        observations = observations.where(A.creator_id == creator_id)
    o = observations.subquery().c
    valid = and_(
        o.likes.is_not(None),
        o.comments.is_not(None),
        o.views > 0,
        o.sync_status == "SYNCED",
        o.scopes.any("read_insights"),
    )
    stats = (
        select(
            o.creator_id,
            func.avg(o.views).label("avg_views"),
            func.count().label("samples"),
            func.avg(o.views).filter(o.rank <= 5).label("recent"),
            func.avg(o.views).filter(o.rank.between(6, 10)).label("prior"),
            func.stddev_pop(o.views).label("spread"),
            (
                100.0
                * func.sum(o.likes + o.comments).filter(valid)
                / func.nullif(func.sum(o.views).filter(valid), 0)
            ).label("engagement"),
        )
        .group_by(o.creator_id)
        .subquery()
        .c
    )
    name = func.coalesce(C.display_name, accounts.c.handle)
    rate = case((C.publish_rate, C.custom_rates["post"].as_float()))
    followers = accounts.c.followers
    consistency = case(
        (stats.samples < 5, None),
        (and_(stats.samples >= 10, stats.prior > 0, stats.recent >= stats.prior * 1.2), "GROWING"),
        (stats.spread <= stats.avg_views * 0.5, "CONSISTENT"),
        (stats.samples >= 5, "VOLATILE"),
    )
    cols = [
        C.id,
        C.niche,
        C.location,
        C.languages,
        C.audience_fit,
        C.availability,
        C.photo_url,
        name.label("name"),
        accounts.c.platforms,
        followers,
        rate.label("rate_inr"),
        stats.avg_views,
        consistency.label("consistency"),
        (permission(viewer) if viewer.role != Role.ADMIN else User.is_active).label(
            "passport_access"
        ),
    ]
    order = {
        "name": func.lower(name),
        "followers": followers,
        "avg_views": stats.avg_views,
        "rate_inr": rate,
    }
    if creator_id:
        cols.extend([C.bio, C.visibility])
    else:
        engagement = case((permission(viewer, Scope.PRIVATE_ANALYTICS), stats.engagement))
        cols.append(engagement.label("engagement_rate"))
        order["engagement_rate"] = engagement
    query = (
        select(*cols)
        .select_from(C)
        .join(User, User.id == C.id)
        .outerjoin(accounts, accounts.c.creator_id == C.id)
        .outerjoin(stats.creator_id.table, stats.creator_id == C.id)
        .where(User.role == Role.INFLUENCER, User.is_active)
    )
    if creator_id:
        query = query.where(C.id == creator_id)
        if viewer.id == creator_id:
            return query
    query = query.where(C.visibility == "PUBLIC")
    if f.platform:
        query = query.where(accounts.c.creator_id.is_not(None))
    if f.q:
        query = query.where(
            or_(
                *(
                    col.icontains(f.q, autoescape=True)
                    for col in (name, C.niche, C.location, C.bio, C.audience_fit)
                )
            )
        )
    for key in ("niche", "location", "audience_fit"):
        if value := getattr(f, key):
            query = query.where(getattr(C, key).icontains(value, autoescape=True))
    if f.language:
        query = query.where(
            func.lower(f.language)
            == any_(func.string_to_array(func.lower(func.array_to_string(C.languages, ",")), ","))
        )
    if f.min_engagement is not None:
        query = query.where(engagement >= f.min_engagement)
    if f.min_avg_views is not None:
        query = query.where(stats.avg_views >= f.min_avg_views)
    if f.consistency:
        query = query.where(consistency == f.consistency)
    for tier, col, bounds in (
        (
            f.follower_tier,
            followers,
            {
                "NANO": (0, 10000),
                "MICRO": (10000, 50000),
                "MID": (50000, 250000),
                "MACRO": (250000, 1000000),
                "MEGA": (1000000, None),
            },
        ),
        (
            f.pricing_tier,
            rate,
            {
                "UNDER_12000": (0, 12000),
                "12000_39999": (12000, 40000),
                "40000_119999": (40000, 120000),
                "120000_PLUS": (120000, None),
            },
        ),
    ):
        if tier:
            lower, upper = bounds[tier]
            query = query.where(col >= lower)
            if upper:
                query = query.where(col < upper)
    sort = order[f.sort]
    return (
        query.order_by((sort.desc() if f.direction == "desc" else sort.asc()).nulls_last(), C.id)
        .limit(f.limit)
        .offset(f.offset)
    )


async def public_profile(db, creator_id, viewer):
    profile = (await db.execute(directory(viewer, Search(), creator_id, db))).mappings().first()
    if not profile:
        raise HTTPException(403, "Profile unavailable")
    accounts = await db.execute(
        select(A.id, A.platform, A.display_name, A.follower_count, A.last_synced_at)
        .where(A.creator_id == creator_id, connected(db))
        .order_by(A.platform, A.id)
    )
    posts = list(
        await db.execute(
            select(
                Post.id,
                Post.social_account_id,
                Post.published_at,
                Post.media_format,
                Post.topic_id,
                case((Post.platform == Platform.YOUTUBE, Post.views)).label("views"),
            )
            .select_from(A)
            .join(Post, post_join(db))
            .where(A.creator_id == creator_id, connected(db))
            .order_by(Post.published_at, Post.id)
        )
    )
    platforms = []
    for a in accounts:
        rows = [p for p in posts if p.social_account_id == a.id]
        views = [p.views for p in rows if p.views is not None]
        platforms.append(
            dict(
                platform=a.platform,
                display_name=a.display_name,
                followers=a.follower_count,
                last_synced_at=a.last_synced_at,
                posts=len(rows),
                avg_views=sum(views) / len(views) if views else None,
            )
        )
    # Expose only counts of original collaborations. Never expose client spend or deadlines.
    campaigns = set()
    monthly = defaultdict(set)
    for payload, published in await db.execute(
        select(CampaignEvent.payload, Post.published_at)
        .join(Post, Post.id == CampaignEvent.post_id)
        .join(A, post_join(db))
        .where(
            connected(db),
            A.creator_id == creator_id,
            CampaignEvent.occurred_at <= datetime.now(UTC),
        )
    ):
        if payload.get("original") and payload.get("brand_id") and payload.get("campaign_id"):
            campaigns.add((payload["brand_id"], payload["campaign_id"]))
            monthly[published.strftime("%Y-%m")].add((payload["brand_id"], payload["campaign_id"]))
    months = timeline(posts, [])
    observations = defaultdict(list)
    for p in posts:
        if p.views is not None:
            observations[p.published_at.strftime("%Y-%m")].append(p.views)
    for m in months:
        sample = observations[m["month"]]
        m["collaborations"] = len(monthly[m["month"]])
        m["variation_pct"] = (
            round(100 * pstdev(sample) / mean(sample), 1)
            if len(sample) >= 3 and sum(sample)
            else None
        )
        if not sample:
            m["irregular_spikes"] = None
    return {
        **profile,
        "accounts": platforms,
        "months": [
            {k: v for k, v in m.items() if k not in {"due", "on_time", "disclosures_verified"}}
            for m in months
        ],
        "collaborations": {"brands": len({x for x, _ in campaigns}), "campaigns": len(campaigns)},
    }
