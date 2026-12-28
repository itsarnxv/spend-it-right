"""Read published results without training, joining sources, or exposing private candidates."""

import hashlib
from datetime import UTC, datetime
from importlib.metadata import version

from fastapi import HTTPException
from sqlalchemy import func, select

from backend.app.config import IntelligenceSettings
from backend.app.models.campaigns import Campaign
from backend.app.models.intelligence import IntelligenceRun, PublicAdvertisement
from backend.app.models.planner import PlannerPlan
from backend.app.models.trustgate import Product, TrustEvent
from backend.app.services import planner
from backend.app.services.workspace_scope import campaign_scope, product_scope
from ml_engine.agents.publications import prior_runs


def card(name, source, model, status, time, fresh, history, alerts):
    return dict(
        name=name,
        source=source,
        model=model,
        status=status,
        last_run=time,
        freshness=fresh,
        history=history,
        alerts=alerts,
    )


def benchmarks(source):
    cards = []
    reports = {}
    ids = set()
    for name, folder, schema in [
        ("Trend Scout", "trend_scout", planner.Trends),
        ("Influencer Intel", "influencer_intel", planner.Intel),
        ("Campaign Auditor", "campaign_auditor", planner.Audit),
    ]:
        try:
            data = planner.read(schema, folder, source)
            report = data.evaluation
            if report.data_source_type != source:
                raise ValueError
            path = planner.REPORTS / folder / f"{source}.json"
            published = datetime.fromtimestamp(path.stat().st_mtime, UTC)
            revision = hashlib.sha256(data.model_dump_json().encode()).hexdigest()[:10]
        except (HTTPException, OSError, ValueError):
            cards.append(
                card(
                    name,
                    source,
                    None,
                    "UNAVAILABLE",
                    None,
                    None,
                    [],
                    ["No valid snapshot for this source."],
                )
            )
            continue
        ids.add(report.dataset_id)
        reports[folder] = report
        alerts = []
        if folder == "trend_scout":
            model = data.metadata.model
            fresh = data.metadata.origin
            history = [
                f"{t.label} · {sum(t.forecast):.1f} posts over four weeks"
                for t in data.topics
                if t.eligible
            ][:10]
            for key in ("LastMonthFastestGrowersBaseline", "RandomChoiceBaseline"):
                if "ARIMA" not in report.averages or key not in report.averages:
                    alerts.append("Missing mandatory baseline or model.")
                elif (
                    report.averages["ARIMA"].precision_at_10 <= report.averages[key].precision_at_10
                ):
                    alerts.append(f"ARIMA precision did not exceed {key}.")
        elif folder == "influencer_intel":
            model = report.model
            fresh = report.as_of
            history = [
                f"{p.creator_id} · {p.pred_median:,.0f} {report.metric} "
                f"({p.pred_low:,.0f}–{p.pred_high:,.0f})"
                for p in list(data.forecasts.values())[:10]
            ]
            for tier, m in report.history_only.final_test.per_tier.items():
                if not 0.75 < m.coverage < 0.85:
                    alerts.append(f"{tier} coverage {m.coverage:.1%} outside target.")
        else:
            model = "Integrity ensemble"
            fresh = report.as_of
            history = [
                f"{key} · {p.integrity.trust_status}" for key, p in list(data.profiles.items())[:10]
            ]
            for kind, m in report.per_alteration.items():
                if m.campaign_auditor.recall < m.largest_jump_baseline.recall:
                    alerts.append(f"{kind} recall below largest jump.")
        try:
            history += prior_runs(path, report, published)
        except (OSError, ValueError):
            alerts.append("Prior run log unavailable or inconsistent.")
        cards.append(
            card(
                name,
                source,
                f"{model} · {revision}",
                "PUBLISHED",
                published,
                fresh,
                history,
                alerts,
            )
        )
    if len(ids) > 1:
        for c in cards:
            c["alerts"].append("Dataset versions differ. Do not combine these reports.")
    return cards, reports


async def operations(db, user):
    config = IntelligenceSettings()
    runs = list(
        await db.scalars(
            select(IntelligenceRun).order_by(IntelligenceRun.started_at.desc()).limit(10)
        )
    )
    latest = runs[0] if runs else None
    ads = []
    warnings = []
    for r in runs:
        item = r.sources.get("meta_ad_library", {})
        state = item.get("status", r.status)
        ads.append(
            f"{r.started_at:%Y-%m-%d %H:%M} UTC · {state} · {item.get('count', 0)} collected"
        )
        if state in ("FAILED", "RESTRICTED"):
            warnings.append(f"{r.started_at:%Y-%m-%d %H:%M} UTC · Meta {state.lower()}")
    observed = await db.scalar(select(func.max(PublicAdvertisement.last_seen_at)))
    events = (
        await db.execute(
            select(TrustEvent.created_at, Product.name, Product.created_at)
            .join(Product)
            .where(product_scope(user), TrustEvent.action == "trustgate.submitted")
            .order_by(TrustEvent.created_at.desc())
            .limit(10)
        )
    ).all()
    plans = (
        await db.execute(
            select(
                PlannerPlan.created_at,
                Campaign.name,
                Campaign.budget_inr,
                PlannerPlan.snapshot["as_of"].as_string(),
            )
            .join(Campaign, Campaign.plan_id == PlannerPlan.id)
            .where(campaign_scope(user))
            .order_by(PlannerPlan.created_at.desc())
            .limit(10)
        )
    ).all()
    return [
        card(
            "Ad Intelligence",
            "PUBLIC",
            f"Meta {config.meta_graph_version}",
            latest.sources.get("meta_ad_library", {}).get("status", latest.status)
            if latest
            else "NO RUNS",
            latest.started_at if latest else None,
            observed,
            ads,
            warnings,
        ),
        card(
            "TrustGate AI",
            "WORKSPACE",
            "Document rules · API 0.1.0",
            "PRECHECKED" if events else "NO RUNS",
            events[0][0] if events else None,
            events[0][2] if events else None,
            [f"{t:%Y-%m-%d %H:%M} UTC · {name} · pre-check" for t, name, _ in events],
            [
                f"{when:%Y-%m-%d %H:%M} UTC · {name} · {action}"
                for when, name, action in await db.execute(
                    select(TrustEvent.created_at, Product.name, TrustEvent.action)
                    .join(Product)
                    .where(
                        product_scope(user),
                        TrustEvent.action.in_(["trustgate.REJECTED", "information.requested"]),
                    )
                    .order_by(TrustEvent.created_at.desc())
                    .limit(10)
                )
            ],
        ),
        card(
            "Spending Planner",
            "WORKSPACE",
            f"OR-Tools {version('ortools')}",
            "SAVED" if plans else "NO RUNS",
            plans[0][0] if plans else None,
            plans[0][3] if plans else None,
            [
                f"{t:%Y-%m-%d %H:%M} UTC · {name} · ₹{budget:,} budget"
                for t, name, budget, _ in plans
            ],
            [
                f"{name} · awaiting human budget approval"
                for name in await db.scalars(
                    select(Campaign.name)
                    .where(campaign_scope(user), Campaign.status == "PENDING_APPROVAL")
                    .limit(10)
                )
            ],
        ),
    ]
