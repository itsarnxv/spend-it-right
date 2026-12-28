"""Re-solve the frozen pool. Unobserved alternative outcomes are never imputed."""

from collections import Counter, defaultdict
from datetime import timedelta
from itertools import combinations
from math import isfinite
from statistics import median

from ml_engine.planner.optimizer import CAP, DECAY, MEGA, Candidate, Weights, solve


def budget_regret_score(optimal: float, chosen: float) -> float | None:
    if not (isfinite(optimal) and isfinite(chosen) and 0 <= chosen <= optimal):
        raise ValueError("Expected a feasible chosen value below or equal to the optimum")
    return (optimal - chosen) / optimal if optimal else None


def total(posts, values):
    return sum(sum(values[key][:count]) for key, count in posts.items())


def hindsight(
    candidates: list[Candidate],
    budget: int,
    chosen: dict[str, int],
    observed: dict[str, list],
    *,
    target=4,
):
    """Observed slots already reflect fatigue. Compare like-for-like with no second discount."""
    slots = {}
    missing = []
    eligible = sorted((c for c in candidates if not c.exclusion), key=lambda c: c.price)
    for c in eligible:
        if c.price > budget:
            continue
        # Reserve enough other first posts to satisfy the target and the two-mega limit.
        remaining = budget
        megas = int(c.followers >= MEGA)
        partners = 0
        for other in eligible:
            if other is c or (megas == 2 and other.followers >= MEGA):
                continue
            remaining -= other.price
            megas += int(other.followers >= MEGA)
            partners += 1
            if partners == target - 1:
                break
        n = max(0, min(3, CAP // c.price, remaining // c.price)) if partners == target - 1 else 0
        values = observed.get(c.creator_id, [])[:n]
        if len(values) != n or any(v is None or v < 0 or not isfinite(v) for v in values):
            missing.append(c.creator_id)
            continue
        # The solver requires three coefficients, even for mathematically unreachable slots.
        slots[c.creator_id] = values + [0] * (3 - n)
    if missing:
        return {"status": "INSUFFICIENT_HISTORY", "missing_creators": missing}
    optimum = solve(
        candidates,
        budget,
        Weights(risk=0, trust=0, growth=0),
        decay=(1, 1, 1),
        realized=slots,
        target=target,
    )
    best = total(optimum.posts, slots)
    actual = total(chosen, slots)
    return {
        "status": "OBSERVED_REPLAY" if best else "ZERO_DENOMINATOR",
        "optimal_posts": optimum.posts,
        "chosen_performance": actual,
        "optimal_performance": best,
        "regret_score": budget_regret_score(best, actual),
    }


def simulate(candidates, budget, weights, chosen, exclude, observed, *, aligned=False, target=4):
    pool = [c for c in candidates if c.creator_id != exclude]
    alt = solve(pool, budget, weights, aligned=aligned, target=target)
    estimates = {c.creator_id: [c.median * d for d in DECAY] for c in candidates}

    def measured(posts):
        for k, n in posts.items():
            if len(observed.get(k, [])) < n or None in observed[k][:n]:
                return None
        return total(posts, observed)

    return {
        "excluded_creator": exclude,
        "alternative_posts": alt.posts,
        "spend_inr": alt.spend,
        "reserve_inr": budget - alt.spend,
        "chosen_expected": total(chosen, estimates),
        "alternative_expected": total(alt.posts, estimates),
        "chosen_observed": measured(chosen),
        "alternative_observed_proxy": measured(alt.posts),
        "basis": "Same-window posts are proxies. Unexecuted scenarios have no actual results.",
    }


def timeline(posts, deliveries):
    """One row per observed month, with no interpolation across missing data."""
    months = defaultdict(list)
    for post in posts:
        months[post.published_at.strftime("%Y-%m")].append(post)
    deadlines = defaultdict(list)
    for item in deliveries:
        deadlines[item.due_date.strftime("%Y-%m")].append(item)
    result = []
    previous = None
    topic = None
    history = []
    for month in sorted(months.keys() | deadlines.keys()):
        rows = months[month]
        values = [p.views for p in rows if p.views is not None]
        current = median(values) if values else None
        topics = Counter(str(p.topic_id) for p in rows if p.topic_id)
        dominant = topics.most_common(1)[0][0] if topics else None
        baseline = median(history[-10:]) if len(history) >= 3 else None
        due = deadlines[month]
        result.append(
            {
                "month": month,
                "posts": len(rows),
                "median_views": current,
                "view_growth": current / previous - 1 if previous and current is not None else None,
                "dominant_topic": dominant,
                "topic_shift": dominant != topic if topic and dominant else None,
                "format_counts": dict(Counter(p.media_format for p in rows)),
                "irregular_spikes": sum(v >= 5 * baseline for v in values) if baseline else None,
                "due": len(due),
                "on_time": sum(
                    bool(d.published_at and d.published_at.date() <= d.due_date) for d in due
                ),
                "disclosures_verified": sum(d.ad_disclosure_verified for d in due),
            }
        )
        history.extend(values)
        if current is not None:
            previous = current
        if dominant:
            topic = dominant
    return result


def overlap(a, b):
    """Histogram intersection of comparable cohorts. This cannot identify shared people."""
    if not a or not b or a[0] != b[0]:
        return None
    x, y = a[1], b[1]
    return sum(min(x[k], y[k]) for k in x.keys() & y.keys())


def fatigue(records, audiences, account_by_delivery=None):
    """Evaluate each incremental placement relative to earlier comparable placements."""
    accounts = account_by_delivery or {}
    signals = []
    for i, (when, key, views, placement) in enumerate(records):
        prior = []
        for ts, other, value, prior_id in records[:i]:
            if not when - timedelta(days=60) <= ts < when:
                continue
            same = key == other
            shared = overlap(
                audiences.get(accounts.get(placement, key)),
                audiences.get(accounts.get(prior_id, other)),
            )
            if same or (shared is not None and shared >= 0.75):
                prior.append(value)
        if not prior or not median(prior):
            continue
        base = median(prior)
        signals.append(
            {
                "creator_id": key,
                "deliverable_id": placement,
                "previous_count": len(prior),
                "prior_median_views": base,
                "views": views,
                "change": views / base - 1,
                "diminishing_returns": views < base,
            }
        )
    return signals


def pairs(topics, niches, audiences):
    results = []
    for a, b in combinations(sorted(topics), 2):
        shared = topics[a] & topics[b]
        distinct = topics[a] ^ topics[b]
        different = bool(niches.get(a) and niches.get(b) and niches[a] != niches[b])
        if not shared or not (distinct or different):
            continue
        redundancy = overlap(audiences.get(a), audiences.get(b))
        if redundancy is None or redundancy >= 0.5:
            continue
        results.append(
            {
                "creators": [a, b],
                "shared_topics": sorted(shared),
                "complementary_topics": sorted(distinct),
                "different_niches": different,
                "demographic_overlap_proxy": redundancy,
            }
        )
    return sorted(results, key=lambda pair: pair["demographic_overlap_proxy"])[:20]
