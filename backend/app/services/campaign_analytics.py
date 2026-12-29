"""Owner-scoped reports. Keep direct events, statistical estimates and missing outcomes distinct."""

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import load_only

from backend.app.config import IntelligenceSettings
from backend.app.graph import repository
from backend.app.models import CreatorProfile, Post, Scope, SocialAccount
from backend.app.models.campaigns import (
    Campaign,
    ConversionEvent,
    TrackingLink,
)
from backend.app.models.campaigns import (
    CampaignAllocation as Allocation,
)
from backend.app.models.campaigns import (
    CampaignDeliverable as Delivery,
)
from backend.app.models.planner import PlannerPlan
from backend.app.services.campaigns import connected, estimates, grants
from backend.app.services.intelligence_views import active_public_posts, ids
from ml_engine.counterfactual.engine import fatigue, pairs, timeline
from ml_engine.planner.optimizer import Candidate, Weights


async def authorized(db, c, viewer):
    rows = list(await db.scalars(select(Allocation).where(Allocation.campaign_id == c.id)))
    if not rows:
        raise HTTPException(409, "No campaign allocation")
    allowed = await grants(db, viewer)
    accounts = await connected(db, [a.account_id for a in rows])
    if any(r.creator_id not in allowed or r.account_id not in accounts for r in rows):
        raise HTTPException(403, "Campaign analysis requires current analytics grants")
    return rows


async def deliveries(db, rows):
    return list(
        await db.scalars(
            select(Delivery)
            .where(Delivery.allocation_id.in_([a.id for a in rows]))
            .order_by(Delivery.allocation_id, Delivery.slot)
        )
    )


def ratio(numerator, denominator):
    if not denominator:
        return None
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def summarize(rows, items, events):
    cost = sum(a.allocated_budget_inr for a in rows)
    lookup = {r.id: r for r in rows}
    actual = [d for d in items if d.allocation_id in lookup and d.status == "VERIFIED"]
    measured = [d for d in actual if d.actual_views is not None]
    views = sum(d.actual_views for d in measured) if measured else None
    engagement = (
        sum(d.actual_engagement for d in actual)
        if actual and all(d.actual_engagement is not None for d in actual)
        else None
    )
    prediction = sum(estimates(lookup[d.allocation_id], d.slot) for d in measured)

    def bound(field):
        if not measured:
            return None
        return sum(estimates(lookup[d.allocation_id], d.slot, field) for d in measured)

    counts = Counter()
    for row in rows:
        counts.update(events[row.creator_id])
    revenue = Decimal(counts["TRACKED_DIRECT_REVENUE"])
    purchases = counts["TRACKED_DIRECT_PURCHASE"]
    return dict(
        allocated_inr=cost,
        purchased_posts=sum(r.posts_purchased for r in rows),
        verified_posts=len(actual),
        views=views,
        engagement=engagement,
        predicted_views=sum(r.predicted_median for r in rows),
        measured_prediction=prediction if measured else None,
        measured_low=bound("predicted_low"),
        measured_high=bound("predicted_high"),
        error_views=views - prediction if measured else None,
        absolute_percentage_error=abs(views - prediction) / views if views else None,
        tracked_direct=dict(
            clicks=counts["TRACKED_DIRECT_CLICK"],
            site_visits=counts["TRACKED_DIRECT_SITE_VISIT"],
            purchases=purchases,
            revenue_inr=revenue,
            cpa_inr=ratio(cost, purchases),
            roas=ratio(revenue, cost),
        ),
        model_estimated=dict(
            purchases=counts["MODEL_ESTIMATED_PURCHASE"],
            revenue_inr=counts["MODEL_ESTIMATED_REVENUE"],
        )
        if counts["MODEL_ESTIMATED_PURCHASE"]
        else None,
    )


async def report(db, c, rows):
    items = await deliveries(db, rows)
    events = defaultdict(Counter)
    e = ConversionEvent
    totals = await db.execute(
        select(
            TrackingLink.creator_id,
            e.attribution_type,
            e.event_type,
            func.count(),
            func.sum(e.revenue_inr),
        )
        .join(TrackingLink, TrackingLink.id == e.tracking_id)
        .where(
            TrackingLink.campaign_id == c.id,
            TrackingLink.creator_id.in_([r.creator_id for r in rows]),
        )
        .group_by(TrackingLink.creator_id, e.attribution_type, e.event_type)
    )
    for key, source, kind, count, revenue in totals:
        events[key][f"{source}_{kind}"] += count
        events[key][f"{source}_REVENUE"] += revenue
    by_platform = defaultdict(list)
    creators = {}
    for r in rows:
        by_platform[r.platform].append(r)
        details = summarize([r], items, events)
        details["post_comparisons"] = [
            dict(
                slot=d.slot,
                views=d.actual_views,
                measured_low=estimates(r, d.slot, "predicted_low"),
                measured_prediction=estimates(r, d.slot),
                measured_high=estimates(r, d.slot, "predicted_high"),
            )
            for d in items
            if d.allocation_id == r.id and d.status == "VERIFIED" and d.actual_views is not None
        ]
        creators[str(r.creator_id)] = details
    total = summarize(rows, items, events)
    alerts = []
    today = datetime.now(UTC).date()
    lookup = {r.id: r for r in rows}
    for d in items:
        expected = estimates(lookup[d.allocation_id], d.slot)

        def flag(kind, action, delivery=d, median=expected):
            alerts.append(
                dict(
                    kind=kind,
                    deliverable_id=delivery.id,
                    due_date=delivery.due_date,
                    actual_views=delivery.actual_views,
                    expected_views=median,
                    suggestion=action,
                )
            )

        if (d.published_at.date() if d.published_at else today) > d.due_date:
            flag("MISSED_DEADLINE", "Confirm delivery timing and revise the remaining schedule.")
        if d.status == "SUBMITTED":
            flag(
                "DISCLOSURE_REVIEW",
                "Check the advertising disclosure before accepting publication.",
            )
        if d.actual_views is not None and expected > 0:
            if d.actual_views < 0.70 * expected:
                flag(
                    "UNDERPERFORMING", "Review the creative and posting time before the next slot."
                )
            if d.actual_views >= 3 * expected:
                flag("VOLUME_ANOMALY", "Verify the source metrics before extending the placement.")
    return dict(
        campaign_id=c.id,
        total=total,
        by_creator=creators,
        by_platform={k: summarize(v, items, events) for k, v in by_platform.items()},
        budget_utilization=total["allocated_inr"] / c.budget_inr,
        alerts=alerts,
    )


async def ripples(db, c):
    """Follow only campaign-specific links from visible original posts."""
    root = f"Campaign:{c.id}"
    async with repository(db, IntelligenceSettings()) as graph:
        view = await graph.explore(root, depth=4, limit=250)
    posts = {
        f"Content:{post}": str(uid)
        for post, uid in await db.execute(
            active_public_posts(db).where(Post.id.in_(ids(view, "Content")))
        )
    }
    reachable = {
        e.target
        for e in view.edges
        if e.source == root and e.kind == "PUBLISHED" and e.target in posts
    }
    edges = [
        e
        for e in view.edges
        if e.kind == "RIPPLED_FROM"
        and e.properties.get("campaign_id") == str(c.id)
        and e.source in posts
        and e.target in posts
    ]
    links = []
    while reachable:
        next_layer = set()
        for edge in edges:
            if edge.target in reachable:
                links.append(
                    dict(
                        parent_post=edge.target,
                        child_post=edge.source,
                        parent_creator=posts[edge.target],
                        responding_creator=posts[edge.source],
                        evidence_source=edge.evidence_source,
                        confidence=edge.confidence,
                    )
                )
                next_layer.add(edge.source)
        edges = [e for e in edges if e.target not in reachable]
        reachable = next_layer
    return {"links": links, "truncated": view.truncated}


async def frozen(db, c):
    record = await db.get(PlannerPlan, c.plan_id)
    if not record or record.snapshot.get("data_source_type") != db.sync_session.post_source:
        raise HTTPException(409, "Live snapshot required")
    return record.snapshot


async def replay(db, c, viewer, rows):
    snapshot = await frozen(db, c)
    candidates = [Candidate(**raw) for raw in snapshot["pool"]]
    accounts = {k: UUID(v) for k, v in snapshot["accounts"].items()}
    allowed = await grants(db, viewer)
    active = await connected(db, accounts.values())
    if any(UUID(k) not in allowed or v not in active for k, v in accounts.items()):
        raise HTTPException(403, "Replay requires current permission for the full candidate pool")
    observed = defaultdict(list)
    if c.activated_at:
        cutoff = min(
            c.completed_at or datetime.now(UTC),
            datetime.combine(c.end_date, datetime.max.time(), tzinfo=UTC),
        )
        posts = await db.scalars(
            select(Post)
            .where(
                Post.social_account_id.in_(accounts.values()),
                Post.data_source_type == db.sync_session.post_source,
                Post.published_at >= c.activated_at,
                Post.published_at <= cutoff,
            )
            .order_by(Post.published_at, Post.id)
        )
        items = await deliveries(db, rows)
        keys = {r.id: str(r.creator_id) for r in rows}
        for d in items:
            observed[keys[d.allocation_id]].append(
                d.actual_views if d.status == "VERIFIED" else None
            )
        used = {d.post_id for d in items}
        for post in posts:
            key = str(post.creator_id)
            if post.id not in used and accounts.get(key) == post.social_account_id:
                observed[key].append(post.views)
    chosen = {str(r.creator_id): r.posts_purchased for r in rows}
    return candidates, Weights.model_validate(snapshot["weights"]), chosen, observed


async def time_machine(db, c, rows, creator_id, viewer):
    row = next((a for a in rows if a.creator_id == creator_id), None)
    if not row:
        raise HTTPException(404, "Creator is outside this campaign")
    end = datetime.now(UTC)
    start = end - timedelta(days=548)
    posts = list(
        await db.scalars(
            select(Post)
            .where(
                Post.creator_id == creator_id,
                Post.social_account_id == row.account_id,
                Post.data_source_type == db.sync_session.post_source,
                Post.published_at.between(start, end),
            )
            .order_by(Post.published_at)
        )
    )
    due = list(
        await db.scalars(
            select(Delivery)
            .join(Allocation, Allocation.id == Delivery.allocation_id)
            .join(Campaign, Campaign.id == Allocation.campaign_id)
            .where(
                Campaign.brand_id == viewer if viewer == c.brand_id else Campaign.id == c.id,
                Allocation.account_id == row.account_id,
                Delivery.due_date.between(start.date(), end.date()),
            )
        )
    )
    span = (posts[-1].published_at - posts[0].published_at).days if posts else 0
    return dict(
        creator_id=creator_id, months=timeline(posts, due), span_days=span, full_year=span >= 365
    )


async def autopsy(db, c, rows):
    data = await report(db, c, rows)
    total = data["total"]
    complete = total["purchased_posts"] == total["verified_posts"] and all(
        d.actual_views is not None for d in await deliveries(db, rows)
    )
    delta = total["error_views"]
    verdict = "INCOMPLETE"
    if complete:
        verdict = "ABOVE" if delta > 0 else "BELOW" if delta < 0 else "ON_TARGET"
    funnel = total["tracked_direct"]
    evidence = sorted(
        [
            dict(
                creator_id=k,
                views=v["views"],
                expected=v["measured_prediction"],
                delta=v["error_views"],
            )
            for k, v in data["by_creator"].items()
        ],
        key=lambda row: abs(row["delta"] or 0),
        reverse=True,
    )
    snapshot = await frozen(db, c)
    topics = [
        dict(creator_id=raw["creator_id"], topic=raw["topic"], forecast_growth=raw["topic_growth"])
        for raw in snapshot["pool"]
        if raw["creator_id"] in data["by_creator"]
    ]
    findings = [
        f"{total['verified_posts']} of {total['purchased_posts']} placements verified.",
        f"{funnel['clicks']} tracked clicks and {funnel['purchases']} direct purchases. "
        "Promo purchases can occur without a click.",
    ]
    if delta is not None:
        findings.append(
            f"Measured posts differed from their median forecasts by {delta:+,.1f} views."
        )
        lead = next(row for row in evidence if row["delta"] is not None)
        findings.append(
            f"Largest absolute deviation came from {lead['creator_id']} "
            f"with {lead['delta'] or 0:+,.1f} views."
        )
    falling = sum(t["forecast_growth"] < 0 for t in topics)
    findings.append(
        f"{falling} selected creators had negative topic momentum at planning time. "
        "This is context and does not establish causation."
    )
    return dict(
        result=verdict,
        creator_evidence=evidence,
        topic_momentum=topics,
        funnel=funnel,
        model_estimated=total["model_estimated"],
        findings=findings,
    )


async def audiences(db, viewer, rows):
    permitted = await grants(db, viewer, Scope.AUDIENCE_DEMOGRAPHICS)
    ids = {r.account_id for r in rows if r.creator_id in permitted}
    result = {}
    for a in await db.scalars(
        select(SocialAccount)
        .options(
            load_only(
                SocialAccount.id,
                SocialAccount.platform,
                SocialAccount.audience_json,
                raiseload=True,
            )
        )
        .where(
            SocialAccount.id.in_(ids),
            SocialAccount.revoked_at.is_(None),
            SocialAccount.sync_status == "SYNCED",
        )
    ):
        bins = Counter()
        for item in (a.audience_json or {}).get("segments", []):
            if item.get("age_group", "").startswith(("City ·", "Device ·")):
                continue
            value = item.get("viewer_percentage", item.get("followers"))
            if item.get("age_group") and isinstance(value, (float, int)) and value >= 0:
                bins[str(item["age_group"])] += value
        if bins.total() > 0:
            result[a.id] = (a.platform, {k: v / bins.total() for k, v in bins.items()})
    return result


async def fatigue_report(db, c, viewer):
    # Include earlier campaigns for the same brand in the lookback, only emit this campaign.
    end = c.completed_at or datetime.now(UTC)
    start = (c.activated_at or end) - timedelta(days=60)
    permitted = await grants(db, viewer)
    results = (
        await db.execute(
            select(Delivery, Allocation)
            .join(Allocation, Delivery.allocation_id == Allocation.id)
            .join(Campaign, Campaign.id == Allocation.campaign_id)
            .where(
                Campaign.brand_id == viewer if viewer == c.brand_id else Campaign.id == c.id,
                Allocation.creator_id.in_(permitted),
                Delivery.status == "VERIFIED",
                Delivery.published_at.between(start, end),
                Delivery.actual_views.is_not(None),
            )
            .order_by(Delivery.published_at, Delivery.id)
        )
    ).all()
    live = await connected(db, {a.account_id for _, a in results})
    results = [(d, a) for d, a in results if a.account_id in live]
    cohort = await audiences(db, viewer, [a for _, a in results])
    current = set()
    account_by_delivery = {}
    records = []
    for d, row in results:
        account_by_delivery[d.id] = row.account_id
        if row.campaign_id == c.id:
            current.add(d.id)
        records.append((d.published_at, str(d.creator_id), d.actual_views, d.id))
    return dict(
        window_days=60,
        placements=[
            f
            for f in fatigue(records, cohort, account_by_delivery)
            if f["deliverable_id"] in current
        ],
        basis="Same creator or at least 75% age distribution overlap. "
        "Diminishing views warrant a review of audience saturation.",
    )


async def collaborations(db, viewer, rows):
    by_account = await audiences(db, viewer, rows)
    cohort = {
        str(a.creator_id): by_account[a.account_id] for a in rows if a.account_id in by_account
    }
    topics = defaultdict(set)
    niches = {}
    async with repository(db, IntelligenceSettings()) as graph:
        for row in rows:
            key = str(row.creator_id)
            if key not in cohort:
                continue
            profile = await db.get(CreatorProfile, row.creator_id)
            if profile.visibility != "PUBLIC":
                continue
            niches[key] = profile.niche
            origin = f"Creator:{key}"
            view = await graph.explore(origin, depth=2, limit=250)
            content = {e.target for e in view.edges if e.source == origin and e.kind == "PUBLISHED"}
            topics[key].update(
                e.target for e in view.edges if e.source in content and e.kind == "DISCUSSES_TREND"
            )
    return dict(
        pairs=pairs(topics, niches, cohort),
        basis="Shared MKG topics, distinct topic or niche, and under 50% age distribution overlap. "
        "Demographic similarity cannot measure unique audience duplication.",
    )
