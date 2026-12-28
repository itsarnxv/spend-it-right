"""Join only matching offline agent outputs. No caller-supplied performance or prices."""

from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError

from ml_engine.agents.campaign_auditor.alignment import BriefScorer
from ml_engine.agents.campaign_auditor.schemas import Snapshot as Audit
from ml_engine.agents.influencer_intel.schemas import Snapshot as Intel
from ml_engine.agents.trend_scout.schemas import Snapshot as Trends
from ml_engine.planner.catalog import Catalog, RateCards
from ml_engine.planner.explainer import Campaign, Decision, Optimize, Simulate, explain
from ml_engine.planner.optimizer import Candidate, InfeasibleBudgetError
from ml_engine.planner.pricing import PricingMode, price_per_post

REPORTS = Path(__file__).resolve().parents[3] / "artifacts"


@lru_cache(maxsize=12)
def _read(model, path, version):
    return model.model_validate_json(path.read_bytes())


def read(model, folder, source, suffix=""):
    path = REPORTS / folder / f"{source}{suffix}.json"
    try:
        stat = path.stat()
        return _read(model, path, (stat.st_ino, stat.st_mtime_ns, stat.st_size))
    except (OSError, ValidationError):
        raise HTTPException(503, f"Missing or invalid {folder}{suffix} snapshot") from None


def pool(campaign: Campaign, source):
    catalog = read(Catalog, "planner", source)
    validation = catalog.validation
    intel = read(Intel, "influencer_intel", source)
    audit = read(Audit, "campaign_auditor", source)
    trends = read(Trends, "trend_scout", source)
    metadata = [validation, intel.evaluation, audit.evaluation, trends.metadata]
    if (
        any(m.data_source_type != source or m.dataset_id != validation.dataset_id for m in metadata)
        or intel.evaluation.as_of != validation.as_of
        or audit.evaluation.as_of != validation.as_of
        or trends.metadata.origin != validation.as_of + timedelta(microseconds=1)
        or trends.metadata.embedding != catalog.embedding
        or audit.evaluation.embedding != catalog.embedding
        or intel.evaluation.topic_embedding != catalog.embedding
        or catalog.creators.keys() != audit.profiles.keys()
        or catalog.creators.keys() != intel.forecasts.keys()
    ):
        raise HTTPException(503, "Planner requires matching agent snapshots")
    rates = {}
    if campaign.pricing_mode == PricingMode.MARKETPLACE_CUSTOM:
        cards = read(RateCards, "planner", source, ".rates")
        if (
            cards.dataset_id != validation.dataset_id
            or cards.data_source_type != source
            or not cards.custom_rates.keys() <= catalog.creators.keys()
        ):
            raise HTTPException(503, "Rate cards do not match this source")
        rates = cards.custom_rates
    topics = {t.topic_id: t for t in trends.topics}
    scorer = BriefScorer(campaign.brief, audit.idf)
    candidates = []
    for key in campaign.creator_ids or catalog.creators:
        if key not in catalog.creators:
            raise HTTPException(404, "Unknown creator in this source")
        identity = catalog.creators[key]
        topic = topics.get(identity.topic_id)
        if topic is None:
            raise HTTPException(503, "Unmatched topic in planner snapshot")
        forecast = intel.forecasts[key]
        check = scorer.audit(key, audit.profiles[key])
        flags = tuple(flag.code for flag in check.integrity_flags)
        try:
            price = price_per_post(
                identity.followers, campaign.pricing_mode, rates.get(key), campaign.rate_key
            )
        except ValueError:
            price = None
        candidates.append(
            Candidate(
                key,
                identity.followers,
                price,
                forecast.pred_low,
                forecast.pred_median,
                forecast.pred_high,
                check.trust_risk_score,
                topic.growth_rate if topic.eligible else 0,
                topic.label if topic.eligible else f"{topic.label} (insufficient recent volume)",
                check.brief_fit_score,
                bool(check.hard_violation_score) or "AVOID_LIST_CONFLICT" in flags,
                check.trust_status == "HIGH_RISK",
                flags,
            )
        )
    return candidates, validation, intel.evaluation.metric


def recommend(request: Optimize, source) -> Decision:
    candidates, validation, metric = pool(request, source)
    winner = validation.winner
    recommendation = explain(candidates, request, winner.weights)
    recommendation.risks.append(
        f"Tuning regret averaged {winner.mean_relative_regret:.1%} against hindsight. "
        "Return measures observed performance per INR. Revenue data is unavailable."
    )
    if request.pricing_mode == PricingMode.MARKETPLACE_CUSTOM:
        recommendation.risks.append("Weights were validated at competition prices.")
    return Decision(
        data_source_type=source,
        dataset_id=validation.dataset_id,
        as_of=validation.as_of,
        metric=metric,
        campaign=request,
        weights=winner.weights,
        tuning_mean_roi=winner.mean_roi,
        tuning_mean_relative_regret=winner.mean_relative_regret,
        recommendation=recommendation,
    )


def compare(request: Simulate, source):
    candidates, validation, metric = pool(request, source)
    scenarios = []
    for budget in request.budgets:
        campaign = Optimize(**request.model_dump(exclude={"budgets"}), budget=budget)
        try:
            scenarios.append(
                explain(candidates, campaign, validation.winner.weights, sensitivity=False)
            )
        except InfeasibleBudgetError as e:
            scenarios.append(e.detail)
    return dict(
        data_source_type=source,
        dataset_id=validation.dataset_id,
        as_of=validation.as_of,
        metric=metric,
        weights=validation.winner.weights,
        scenarios=scenarios,
    )
