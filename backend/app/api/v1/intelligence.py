from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from neo4j.exceptions import DriverError, Neo4jError
from sqlalchemy import func, select

from backend.app.config import IntelligenceSettings
from backend.app.core.permissions import Current
from backend.app.core.screens import screen
from backend.app.database import DB
from backend.app.graph import Subgraph, repository
from backend.app.models import Role
from backend.app.models.intelligence import IntelligenceRun, PublicAdvertisement
from backend.app.services.ad_intelligence import AdResponse, Comparison
from backend.app.services.intelligence_views import collection, graph_view

router = APIRouter(tags=["intelligence"])
Limit = Annotated[int, Query(ge=1, le=250)]
Offset = Annotated[int, Query(ge=0)]


async def latest(db):
    return await db.scalar(
        select(IntelligenceRun)
        .where(IntelligenceRun.last_sync_at.is_not(None))
        .order_by(IntelligenceRun.last_sync_at.desc())
        .limit(1)
    )


def public_signals(synced):
    return (
        [
            {
                k: v
                for k, v in item.items()
                if k in ("kind", "topic", "previous_week", "current_week", "basis")
            }
            for item in synced.feed
            if item["kind"] in ("TREND_EARLY_WARNING", "MARKETING_OPPORTUNITY")
        ]
        if synced
        else []
    )


@router.get("/intelligence/status", dependencies=[screen(6)])
async def status(db: DB, actor: Current):
    runs = list(
        await db.scalars(
            select(IntelligenceRun).order_by(IntelligenceRun.started_at.desc()).limit(10)
        )
    )
    synced = await latest(db)
    shared = await collection(db, actor.user)
    current = runs[0] if runs else None
    shared["cycle"] = (
        dict(
            status=current.status,
            started_at=current.started_at,
            stages=[{"stage": s["stage"], "status": s["status"]} for s in current.stages],
        )
        if current
        else None
    )
    sources = next((r.sources for r in runs if r.sources), {})
    if actor.user.role != Role.ADMIN:
        safe = {
            k: {"status": v["status"]}
            for k, v in sources.items()
            if actor.user.role != Role.INFLUENCER or k in ("posts", "analytics")
        }
        return {
            **shared,
            "sources": safe,
            "last_sync_at": synced.last_sync_at if synced else None,
            "feed": public_signals(synced)[:100],
        }
    return {
        **shared,
        "last_sync_at": synced.last_sync_at if synced else None,
        "sources": sources,
        "restricted_connectors": [k for k, v in sources.items() if v["status"] == "RESTRICTED"],
        "failed_connectors": [k for k, v in sources.items() if v["status"] == "FAILED"],
        "runs": [
            {
                "id": r.id,
                "started_at": r.started_at,
                "last_sync_at": r.last_sync_at,
                "status": r.status,
                "stages": r.stages,
                "sources": r.sources,
            }
            for r in runs
        ],
        "feed": synced.feed[:100] if synced else [],
    }


@router.get("/intelligence/opportunities", dependencies=[screen(6)])
async def opportunities(db: DB, actor: Current, limit: Limit = 100, offset: Offset = 0):
    synced = await latest(db)
    if actor.user.role != Role.ADMIN:
        return public_signals(synced)[offset : offset + limit]
    return synced.feed[offset : offset + limit] if synced else []


@router.get("/graph/explore", dependencies=[screen(9)])
async def explore(
    db: DB,
    actor: Current,
    node_id: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
    depth: Annotated[int, Query(ge=1, le=4)] = 2,
    limit: Limit = 100,
) -> Subgraph:
    try:
        async with repository(db, IntelligenceSettings()) as graph:
            root = (
                node_id.replace("Conversion:", "Campaign:", 1)
                if node_id and node_id.startswith("Conversion:")
                else node_id
            )
            result = await graph.explore(root, depth, limit)
            return await graph_view(db, actor.user, result, limit, root)
    except (DriverError, Neo4jError, OSError):
        raise HTTPException(503, "Graph unavailable") from None


@router.get("/ads", dependencies=[screen(8)])
async def ads(
    db: DB,
    limit: Limit = 100,
    offset: Offset = 0,
    advertiser_name: str | None = None,
    platform: str | None = None,
    category: str | None = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    latest_first: bool = False,
) -> list[AdResponse]:
    ad = PublicAdvertisement
    query = select(ad).where(ad.first_seen_at <= datetime.now(UTC))
    if advertiser_name:
        query = query.where(ad.advertiser_name == advertiser_name)
    if platform:
        query = query.where(ad.platform == platform)
    if category:
        query = query.where(ad.product_category == category)
    if search:
        from sqlalchemy import or_

        query = query.where(
            or_(
                *(
                    column.icontains(search, autoescape=True)
                    for column in (
                        ad.advertiser_name,
                        ad.brand_id,
                        ad.ad_copy,
                        ad.cta_text,
                        ad.product_category,
                    )
                )
            )
        )
    query = query.order_by(ad.last_seen_at.desc())
    if latest_first:
        query = query.order_by(ad.first_seen_at.desc())
    rows = await db.scalars(
        query.order_by(ad.platform, ad.ad_external_id).offset(offset).limit(limit)
    )
    return [AdResponse.model_validate(row) for row in rows]


@router.get("/ads/filters", dependencies=[screen(8)])
async def filters(db: DB):
    ad = PublicAdvertisement

    async def options(column):
        return list(
            await db.scalars(
                select(column)
                .distinct()
                .where(column.is_not(None), ad.first_seen_at <= datetime.now(UTC))
                .order_by(column)
            )
        )

    return {
        "platforms": await options(ad.platform),
        "categories": await options(ad.product_category),
    }


@router.get("/ads/competitor-comparison", dependencies=[screen(8)])
async def comparison(db: DB, limit: Limit = 100, offset: Offset = 0) -> list[Comparison]:
    ad = PublicAdvertisement
    now = datetime.now(UTC)
    last = now - timedelta(days=7)
    prior = last - timedelta(days=7)
    count = func.count()
    query = (
        select(
            ad.advertiser_name,
            ad.platform,
            count.label("observed_ads"),
            count.filter(ad.first_seen_at > last).label("first_seen_last_7_days"),
            count.filter(ad.first_seen_at > prior, ad.first_seen_at <= last).label(
                "first_seen_previous_7_days"
            ),
        )
        .where(ad.first_seen_at <= now)
        .group_by(ad.advertiser_name, ad.platform)
        .order_by(count.desc(), ad.advertiser_name, ad.platform)
        .limit(limit)
        .offset(offset)
    )
    return [Comparison.model_validate(row) for row in (await db.execute(query)).mappings()]
