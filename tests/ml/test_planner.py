from dataclasses import replace
from itertools import product
from random import Random

import pytest

from ml_engine.data.splits import WINDOW, DataLeakageError
from ml_engine.planner.catalog import Validation
from ml_engine.planner.optimizer import (
    CAP,
    DECAY,
    MEGA,
    Candidate,
    InfeasibleBudgetError,
    Weights,
    minimum_budget,
    solve,
)
from ml_engine.planner.pricing import PricingMode, price_per_post
from ml_engine.planner.tune_weights import validate

W = Weights(risk=0.1, trust=10, growth=10)


@pytest.mark.parametrize(
    "limit,below,at",
    [
        (10_000, 5000, 12000),
        (50_000, 12000, 40000),
        (250_000, 40000, 120000),
        (1_000_000, 120000, 300000),
    ],
)
def test_card_transitions(limit, below, at):
    assert price_per_post(limit - 1) == below
    assert price_per_post(limit) == at


def test_custom_price_has_no_competition_fallback():
    mode = PricingMode.MARKETPLACE_CUSTOM
    assert price_per_post(MEGA, mode, {"post": 15500.0}) == 15500
    for rates in (None, {}, {"post": True}, {"post": 1.5}, {"post": 0}):
        with pytest.raises(ValueError):
            price_per_post(MEGA, mode, rates)


def creator(i, followers=5000, median=500):
    return Candidate(
        str(i), followers, price_per_post(followers), median / 2, median, median * 2, 0.01, 0.1
    )


def test_invalid_follower_counts_cannot_bypass_tier_rules():
    for count in (True, 999999.5, float("inf"), -1):
        with pytest.raises(ValueError):
            replace(creator(1), followers=count)


def test_feasibility_megas_exclusions_and_partial_spend():
    cs = [creator(i) for i in range(4)]
    with pytest.raises(InfeasibleBudgetError) as e:
        solve(cs, 19999, W)
    assert e.value.detail["minimum_budget"] == 20000 and e.value.detail["shortfall"] == 1
    megas = [replace(creator(i, MEGA, 1e9), price=200000) for i in range(4, 8)]
    assert minimum_budget(megas + cs[:2]) == 410000
    assert minimum_budget(megas + cs[:1]) is None
    blocked = [
        replace(creator("D", median=1e12), trust_risk=0.97),
        replace(creator("C", median=1e12), avoid_conflict=True),
        replace(creator("X", median=1e12), price=CAP + 1),
    ]
    plan = solve(cs + megas + blocked, 1000000, W)
    assert not {"C", "D", "X"} & plan.posts.keys()
    selected = [c for c in megas if c.creator_id in plan.posts]
    assert len(selected) == 2
    assert all(plan.posts[c.creator_id] == 1 for c in selected)
    assert plan.spend == 460000
    with pytest.raises(InfeasibleBudgetError) as e:
        solve(cs[:3] + blocked, 1000000, W)
    assert e.value.detail["minimum_budget"] is None


def test_campaign_minimum_creators():
    pool = [creator(i) for i in range(6)]
    assert minimum_budget(pool, 5) == 25000
    assert len(solve(pool, 25000, W, target=5).posts) == 5
    with pytest.raises(InfeasibleBudgetError) as exc:
        solve(pool, 25000, W, target=6)
    assert exc.value.detail["shortfall"] == 5000


def test_all_constraints_across_twenty_budgets():
    rng = Random(42)
    cs = [
        creator(i, rng.choice([9000, 10000, 60000, 300000, 2000000]), rng.randint(10, 90000))
        for i in range(60)
    ]
    by_id = {c.creator_id: c for c in cs}
    for budget in [1000000, 600000, 200000] + [rng.randint(100000, 2000000) for _ in range(17)]:
        plan = solve(cs, budget, W)
        assert len(plan.posts) >= 4
        assert sum(by_id[i].followers >= MEGA for i in plan.posts) <= 2
        assert all(1 <= n <= 3 and by_id[i].price * n <= CAP for i, n in plan.posts.items())
        assert sum(by_id[i].price * n for i, n in plan.posts.items()) == plan.spend <= budget
        assert plan.objective == pytest.approx(
            sum(by_id[i].value(W, False) * sum(DECAY[:n]) for i, n in plan.posts.items())
        )


def test_optimum_matches_exhaustive_enumeration_even_with_negative_values():
    cs = [creator(i, median=100 * i + 1) for i in range(5)]
    weights = Weights(risk=0, trust=5000, growth=0)
    d = (1, 0.8, 0.5)
    best = max(
        sum(c.value(weights, False) * sum(d[:n]) for c, n in zip(cs, x, strict=True))
        for x in product(range(4), repeat=len(cs))
        if sum(n > 0 for n in x) >= 4 and sum(x) * 5000 <= 35000
    )
    assert solve(cs, 35000, weights, d).objective == pytest.approx(best)


def test_validation_is_tuning_only_and_persisted(planner_run):
    root, dataset, catalog = planner_run
    result = Validation.model_validate_json((root / "models/planner_weights.json").read_bytes())
    assert result == catalog.validation and len(result.trials) == 27
    assert result.winner.mean_relative_regret == min(t.mean_relative_regret for t in result.trials)
    assert result.end_exclusive == dataset.rows[-1].t_end - WINDOW
    assert result.outcome_count == sum(
        result.origin <= r.published_at < result.end_exclusive for r in dataset.rows
    )
    with pytest.raises(DataLeakageError):
        validate([], dataset.rows[-2:], result.origin, dataset.dataset_id)
