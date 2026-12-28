"""Build reviewable recommendations directly from the integer solution."""

from collections import Counter
from typing import Annotated, Literal

from pydantic import Field, StrictFloat, StrictInt, field_validator

from ml_engine.agents.campaign_auditor.schemas import Brief, Contract, CreatorID, Metadata

from .optimizer import DECAY, MEGA, Candidate, InfeasibleBudgetError, Weights, solve
from .pricing import PricingMode

Budget = Annotated[StrictInt, Field(ge=0, le=10**12)]


class Campaign(Contract):
    brief: Brief
    objective: Literal["MAXIMIZE_PERFORMANCE", "BRIEF_ALIGNED"] = "MAXIMIZE_PERFORMANCE"
    pricing_mode: PricingMode = PricingMode.COMPETITION_RATE_CARD
    rate_key: str = Field(default="post", min_length=1, max_length=120)
    creator_ids: list[CreatorID] | None = Field(default=None, min_length=1, max_length=1000)
    decay: tuple[StrictFloat, StrictFloat, StrictFloat] = DECAY

    @field_validator("decay")
    @classmethod
    def ordered(cls, values):
        if not 1 == values[0] >= values[1] >= values[2] > 0:
            raise ValueError("Invalid fatigue factors")
        return values

    @field_validator("creator_ids")
    @classmethod
    def unique(cls, ids):
        if ids is not None and len(set(ids)) != len(ids):
            raise ValueError("Repeated creator")
        return ids


class Optimize(Campaign):
    budget: Budget


class Simulate(Campaign):
    budgets: list[Budget] = Field(min_length=2, max_length=3)

    @field_validator("budgets")
    @classmethod
    def distinct(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Choose distinct budgets")
        return values


class Estimates(Contract):
    low_estimate: float
    median_estimate: float
    high_estimate: float


class Allocation(Estimates):
    creator_id: str
    followers: int
    posts: int
    price_per_post: int
    allocation: int
    reasons: list[str]
    flags: list[str]
    trust_risk_score: float
    brief_fit_score: float
    topic_growth: float


class Rejection(Contract):
    creator_id: str
    reason: str
    first_post_cost: int | None
    median: float


class Scenario(Contract):
    budget: int
    spend: int
    median_estimate: float
    added: list[str]
    removed: list[str]
    changed_posts: dict[str, int]


class Infeasible(Contract):
    code: Literal["InfeasibleBudgetError"]
    message: str
    budget: int
    minimum_budget: int | None
    shortfall: int | None


class Recommendation(Estimates):
    budget: int
    minimum_budget: int
    total_spend: int
    unspent_reserve: int
    optimized_value: float
    allocations: list[Allocation]
    rejected_alternatives: list[Rejection]
    exclusions: dict[str, int]
    risks: list[str]
    sensitivity: list[Scenario | Infeasible]


class Comparison(Metadata):
    metric: str
    weights: Weights
    scenarios: list[Recommendation | Infeasible] = Field(min_length=2, max_length=3)


class Decision(Metadata):
    metric: str
    campaign: Optimize
    weights: Weights
    tuning_mean_roi: float
    tuning_mean_relative_regret: float
    recommendation: Recommendation


def explain(
    candidates: list[Candidate], request: Optimize, weights: Weights, *, sensitivity=True
) -> Recommendation:
    aligned = request.objective == "BRIEF_ALIGNED"
    return explain_budget(
        candidates,
        request.budget,
        weights,
        aligned=aligned,
        decay=request.decay,
        sensitivity=sensitivity,
    )


def explain_budget(
    candidates: list[Candidate],
    budget: int,
    weights: Weights,
    *,
    aligned=False,
    decay=DECAY,
    sensitivity=True,
    target=4,
) -> Recommendation:
    plan = solve(candidates, budget, weights, decay, aligned=aligned, target=target)
    lookup = {c.creator_id: c for c in candidates}
    reserve = budget - plan.spend
    selected = []
    for key, n in plan.posts.items():
        c = lookup[key]
        factor = sum(decay[:n])
        reasons = [
            f"Trend Scout reports {c.topic} with four-week growth signal {c.topic_growth:+.1%}.",
            f"Influencer Intel estimates {c.median:,.1f} per first post with an 80% range "
            f"of {c.low:,.1f} to {c.high:,.1f}.",
            f"Campaign Auditor scores history risk {c.trust_risk:.3f} and brief fit {c.fit:.3f}.",
            f"The first-post adjusted value is {c.value(weights, aligned):,.2f} "
            f"for INR {c.price:,}.",
        ]
        selected.append(
            Allocation(
                creator_id=key,
                followers=c.followers,
                posts=n,
                price_per_post=c.price,
                allocation=c.price * n,
                low_estimate=c.low * factor,
                median_estimate=c.median * factor,
                high_estimate=c.high * factor,
                reasons=reasons,
                flags=list(c.flags),
                trust_risk_score=c.trust_risk,
                brief_fit_score=c.fit,
                topic_growth=c.topic_growth,
            )
        )
    selected.sort(key=lambda x: (-x.allocation, x.creator_id))
    megas = sum(x.followers >= MEGA for x in selected)
    rejected = []
    # Compare the five unselected creators with the highest raw first-post medians.
    others = sorted(
        (c for c in candidates if c.creator_id not in plan.posts),
        key=lambda c: (-c.median, c.creator_id),
    )
    for c in others[:5]:
        if c.exclusion:
            reason = c.exclusion
        elif c.followers >= MEGA and megas == 2:
            reason = "Both mega-creator slots are occupied."
        elif c.value(weights, aligned) <= 0:
            reason = "Risk-adjusted first-post value is nonpositive."
        elif c.price > reserve:
            reason = (
                f"One post would exceed the remaining INR {reserve:,} by INR {c.price - reserve:,}."
            )
        else:
            reason = "An alternative allocation tied at solver precision."
        rejected.append(
            Rejection(
                creator_id=c.creator_id, reason=reason, first_post_cost=c.price, median=c.median
            )
        )
    changes = []
    if sensitivity:
        for alternative in (budget * 4 // 5, budget * 6 // 5):
            try:
                other = solve(
                    candidates, alternative, weights, decay, aligned=aligned, target=target
                )
            except InfeasibleBudgetError as e:
                changes.append(e.detail)
                continue
            changes.append(
                Scenario(
                    budget=alternative,
                    spend=other.spend,
                    median_estimate=sum(
                        lookup[k].median * sum(decay[:n]) for k, n in other.posts.items()
                    ),
                    added=sorted(other.posts.keys() - plan.posts.keys()),
                    removed=sorted(plan.posts.keys() - other.posts.keys()),
                    changed_posts={
                        k: n
                        for k, n in other.posts.items()
                        if k in plan.posts and n != plan.posts[k]
                    },
                )
            )
    risks = [
        "Summed per-post bounds are scenarios. Joint campaign coverage is unverified.",
        "Performance can change with fatigue, timing and overlapping audiences.",
        "Trust Risk and caption fit require human review. No funds have been committed.",
    ]
    if any(a.flags for a in selected):
        risks.append("Review the listed audit flags on selected creators before approving.")
    if any(lookup[a.creator_id].value(weights, aligned) < 0 for a in selected):
        risks.append(f"The {target}-creator minimum requires accepting negative adjusted value.")
    return Recommendation(
        budget=budget,
        minimum_budget=plan.minimum_budget,
        total_spend=plan.spend,
        unspent_reserve=reserve,
        optimized_value=plan.objective,
        allocations=selected,
        low_estimate=sum(x.low_estimate for x in selected),
        median_estimate=sum(x.median_estimate for x in selected),
        high_estimate=sum(x.high_estimate for x in selected),
        rejected_alternatives=rejected,
        exclusions=dict(Counter(c.exclusion for c in others if c.exclusion)),
        risks=risks,
        sensitivity=changes,
    )
