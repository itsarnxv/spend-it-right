"""Integer-INR CP-SAT optimization with mandatory first posts and exact feasibility."""

from dataclasses import dataclass
from math import isfinite

from ortools.sat.python import cp_model
from pydantic import BaseModel, ConfigDict, NonNegativeFloat

CAP = 350_000
MEGA = 1_000_000
DECAY = (1.0, 0.85, 0.70)


class Weights(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    risk: NonNegativeFloat
    trust: NonNegativeFloat
    growth: NonNegativeFloat


@dataclass(frozen=True)
class Candidate:
    creator_id: str
    followers: int
    price: int | None
    low: float
    median: float
    high: float
    trust_risk: float
    topic_growth: float
    topic: str = ""
    fit: float = 1
    avoid_conflict: bool = False
    critical: bool = False
    flags: tuple[str, ...] = ()

    def __post_init__(self):
        if self.price is not None and (type(self.price) is not int or self.price <= 0):
            raise ValueError("Expected positive whole INR")
        if not (
            0 <= self.low <= self.median <= self.high
            and isfinite(self.high)
            and 0 <= self.trust_risk <= 1
            and 0 <= self.fit <= 1
            and isfinite(self.topic_growth)
            and type(self.followers) is int
            and self.followers >= 0
        ):
            raise ValueError("Invalid creator signals")

    @property
    def exclusion(self):
        if self.avoid_conflict or "AVOID_LIST_CONFLICT" in self.flags:
            return "AVOID_LIST_CONFLICT"
        if self.critical or self.trust_risk >= 0.70:
            return "Unapproved critical trust risk"
        if self.price is None:
            return "Missing configured rate"
        if self.price > CAP:
            return "First post exceeds the INR 350,000 creator cap"
        return None

    def value(self, weights: Weights, aligned: bool):
        expected = self.median * (self.fit if aligned else 1)
        return (
            expected
            - weights.risk * (self.high - self.low) / 2
            - weights.trust * self.trust_risk
            + weights.growth * self.topic_growth
        )


class InfeasibleBudgetError(ValueError):
    def __init__(self, budget, minimum, target=4):
        explanation = (
            f"Fewer than {target} eligible creators satisfy the creator and mega caps."
            if minimum is None
            else f"{target} creators need INR {minimum:,}. Add INR {minimum - budget:,}."
        )
        self.detail = {
            "code": "InfeasibleBudgetError",
            "budget": budget,
            "minimum_budget": minimum,
            "shortfall": None if minimum is None else minimum - budget,
            "message": explanation,
        }
        super().__init__(explanation)


def minimum_budget(candidates: list[Candidate], target=4) -> int | None:
    """Enumerate every possible mega count. One post per creator minimizes cost."""
    if type(target) is not int or target < 4:
        raise ValueError("At least four creators are required")
    small = sorted(c.price for c in candidates if not c.exclusion and c.followers < MEGA)
    mega = sorted(c.price for c in candidates if not c.exclusion and c.followers >= MEGA)
    return min(
        (
            sum(mega[:m]) + sum(small[: target - m])
            for m in range(3)
            if len(mega) >= m and len(small) >= target - m
        ),
        default=None,
    )


@dataclass(frozen=True)
class Solution:
    posts: dict[str, int]
    spend: int
    objective: float
    minimum_budget: int


def solve(
    candidates: list[Candidate],
    budget: int,
    weights: Weights,
    decay=DECAY,
    *,
    aligned=False,
    realized=None,
    target=4,
) -> Solution:
    if type(budget) is not int or budget < 0:
        raise ValueError("Budget must be nonnegative whole INR")
    if len({c.creator_id for c in candidates}) != len(candidates):
        raise ValueError("Each creator must appear once")
    if len(decay) != 3 or not 1 == decay[0] >= decay[1] >= decay[2] > 0:
        raise ValueError("Expected three decreasing positive fatigue factors starting at one")
    minimum = minimum_budget(candidates, target)
    if minimum is None or budget < minimum:
        raise InfeasibleBudgetError(budget, minimum, target)
    model = cp_model.CpModel()
    variables, selected, mega, costs, rewards = {}, [], [], [], []
    for c in candidates:
        if c.exclusion or c.price > budget:
            continue
        key = c.creator_id
        x = [model.new_bool_var(f"x_{key}_{k}") for k in (1, 2, 3)]
        z = model.new_bool_var(f"z_{key}")
        model.add(x[2] <= x[1])
        model.add(x[1] <= x[0])
        model.add(x[0] == z)
        model.add(c.price * sum(x) <= CAP)
        selected.append(z)
        if c.followers >= MEGA:
            mega.append(z)
        variables[key] = (x, c.price)
        costs.extend([c.price] * 3)
        values = realized[key] if realized is not None else [c.value(weights, aligned)] * 3
        rewards.extend(d * v for d, v in zip(decay, values, strict=True))
    flat = [v for x, _ in variables.values() for v in x]
    model.add(sum(selected) >= target)
    model.add(sum(mega) <= 2)
    model.add(cp_model.LinearExpr.weighted_sum(flat, costs) <= budget)
    # Scale only utility. Keep all monetary constraints in unrounded INR.
    scale = min(1_000_000, 2**60 / max(1, sum(map(abs, rewards))))
    model.maximize(cp_model.LinearExpr.weighted_sum(flat, [round(v * scale) for v in rewards]))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = 5 if realized is not None else 1
    if solver.solve(model) != cp_model.OPTIMAL:
        raise TimeoutError("No proven optimum within solver time limit")
    posts = {key: sum(solver.value(v) for v in x) for key, (x, _) in variables.items()}
    spend = sum(n * variables[key][1] for key, n in posts.items())
    return Solution(
        {key: n for key, n in posts.items() if n},
        spend,
        sum(v * solver.value(x) for v, x in zip(rewards, flat, strict=True)),
        minimum,
    )
