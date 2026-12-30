"""Score synthetic predictions offline, or rebuild them with --rebuild."""

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUTPUT = ROOT / "output" / "reproduce"
BUDGETS = ("200000", "600000", "1000000")
ATTACKS = ("spike", "gap", "drift", "mixed")


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def trends(dates, scores):
    """Score top tens and all eligible topic volumes, averaging origins equally."""
    methods = {
        "ARIMA": "ARIMA",
        "ETS": "ETS",
        "MA8": "MA8",
        "LastMonthFastestGrowersBaseline": "last month",
    }
    rows = defaultdict(list)
    origins = sorted(datetime.fromisoformat(k) for k in dates)
    require(
        len(origins) == 5 and origins == [origins[0] + timedelta(weeks=k) for k in range(5)],
        "Expected five weekly origins",
    )
    discounts = [1 / math.log2(k + 2) for k in range(10)]
    for item in dates.values():
        ids = item["topics"]
        require(len(set(ids)) == len(ids) == 60, "Expected 60 eligible topics")
        actual = dict(zip(ids, item["actual"], strict=True))
        prev = dict(zip(ids, item["previous"], strict=True))

        def rank(i, actual=actual, prev=prev):
            change = actual[i] - prev[i]
            return (-change / max(prev[i], 1), -change, i)

        best = set(sorted(ids, key=rank)[:10])

        def score(order, totals, ids=ids, best=best, actual=actual):
            require(
                len(set(order)) == len(order) == 10 and set(order) <= set(ids), "Invalid top ten"
            )
            hits = [i in best for i in order]
            ndcg = sum(d * h for d, h in zip(discounts, hits, strict=True)) / sum(discounts)
            pairs = [(abs(y - actual[i]), actual[i]) for i, y in zip(ids, totals, strict=True)]
            return (
                sum(hits) / 10,
                sum(hits) / len(best),
                ndcg,
                fmean(e for e, _ in pairs),
                fmean(e / y for e, y in pairs if y),
            )

        for key, name in methods.items():
            rows[name].append(score(*item["models"][key]))
        for seed in range(100):
            rows["random"].append(
                score(random.Random(seed).sample(sorted(ids), 10), item["previous"])
            )
    for name, runs in rows.items():
        scores["Trend " + name] = [fmean(v) for v in zip(*runs, strict=True)]


def coverage(actual, bounds):
    return fmean(lo <= value <= hi for value, (lo, hi) in zip(actual, bounds, strict=True))


def intervals(data, scores):
    for key, label in (("history_only", "History"), ("with_draft", "Draft")):

        def observations(split, tier=None, key=key):
            batch = data[split]
            for y, (lo, mid, hi), group in zip(
                batch["actual"], batch[key], batch["tiers"], strict=True
            ):
                require(0 <= lo <= mid <= hi and math.isfinite(hi), "Invalid interval")
                if tier is None or group == tier:
                    yield y, lo, mid, hi

        def covered(rows):
            return fmean(lo <= y <= hi for y, lo, _, hi in rows)

        final = list(observations("final"))
        scores[label + " coverage / MAE / width"] = [
            covered(final),
            fmean(abs(y - m) for y, _, m, _ in final),
            fmean(hi - lo for _, lo, _, hi in final),
        ]
        losses = []
        for j, q in enumerate((0.1, 0.5, 0.9), 1):
            errors = [r[0] - r[j] for r in final]
            losses.append(fmean(max(q * e, (q - 1) * e) for e in errors))
        scores[label + " tuning / pinball 10/50/90"] = [covered(observations("tuning")), *losses]
        if key == "history_only":
            scores["History MID final / NANO tuning"] = [
                covered(observations("final", "MID")),
                covered(observations("tuning", "NANO")),
            ]


def classify(values, threshold, n, kind):
    """Controls are paired separately with each alteration, including in the mixed set."""
    require(len(values) == 4 * n and all(map(math.isfinite, values)), "Invalid challenge cohort")
    negatives = values[:n]
    positives = values[n:] if kind == 3 else values[(kind + 1) * n : (kind + 2) * n]
    tp = sum(v >= threshold for v in positives)
    fp = sum(v >= threshold for v in negatives) * (len(positives) // n)
    auc = fmean((x > y) + 0.5 * (x == y) for x in positives for y in negatives)
    return (
        tp / max(1, tp + fp),
        tp / len(positives),
        2 * tp / (len(positives) + tp + fp),
        fp / len(positives),
        auc,
    )


def audit(demo, validation, scores):
    for i, kind in enumerate(ATTACKS):
        a = classify(demo["scores"], demo["threshold"], 96, i)
        b = classify(demo["jump"], demo["jump_threshold"], 96, i)
        scores["Auditor " + kind] = [a[2], b[2], a[4], b[4]]
        if i == 0:
            scores["Spike recall / jump recall"] = [a[1], b[1]]
        for name in ("baseline", "candidate"):
            t = validation[name]
            scores[name.title() + " " + kind] = [t, *classify(validation["scores"], t, 48, i)[:4]]


def allocation(pool, posts, budget):
    """Reprice selected creators independently, check feasibility and score realized slots."""
    require(len(posts) >= 4, "Too few creators")
    mega = spend = 0
    value = 0.0
    for uid, n in posts.items():
        followers, price, blocked, *actual = pool[uid]
        require(not blocked and type(n) is int and 1 <= n <= 3, "Excluded creator or invalid posts")
        rates = ((10000, 5000), (50000, 12000), (250000, 40000), (1000000, 120000))
        require(price == next((p for limit, p in rates if followers < limit), 300000), "Wrong rate")
        require(price * n <= 350000, "Individual cap exceeded")
        spend += price * n
        mega += followers >= 1000000
        if actual:
            require(len(actual[0]) == 3, "Missing outcomes")
            value += sum(actual[0][j] * d for j, d in enumerate((1, 0.85, 0.7)) if j < n)
    require(mega <= 2 and spend <= budget, "Mega or budget cap exceeded")
    return spend, value


def best_trial(trials):
    require(len(trials) == 27, "Expected 27 weight triples")
    return min(trials, key=lambda t: (t["mean_relative_regret"], -t["mean_roi"]))


def plans(demo, validation, scores):
    stress = demo["stress"]
    for budget, posts in stress["plans"].items():
        allocation(stress["pool"], posts, int(budget))
    scores["Stress budgets passed"] = [len(stress["plans"])]
    weights = best_trial(validation["trials"])["weights"]
    scores["Validation risk / trust / growth"] = [weights[k] for k in ("risk", "trust", "growth")]
    trials = demo["trials"]
    winner = best_trial(trials)
    scores["Tuning trials / rows / ROI / regret"] = [
        len(trials),
        demo["outcome_count"],
        winner["mean_roi"],
        winner["mean_relative_regret"],
    ]
    checks = 0
    for key in BUDGETS:
        budget = int(key)
        posts = demo["plans"][key]
        spent, _ = allocation(demo["pool"], posts, budget)
        scores["Demo INR " + key] = [len(posts), spent, budget - spent]
        pair = validation["plans"][key]
        spend, value = allocation(validation["pool"], pair["plan"], budget)
        _, oracle = allocation(validation["pool"], pair["oracle"], budget)
        require(oracle >= value and oracle > 0, "Invalid hindsight plan")
        scores["Validation INR " + key] = [
            len(pair["plan"]),
            spend,
            value,
            oracle,
            1 - value / oracle,
        ]
        checks += 5
    scores["Validation constraints"] = [checks]


def calculate(demo, validation, reference):
    require(
        demo["source"] == "DEMO_SEED" and validation["source"] == "SYNTHETIC_VALIDATION",
        "Only isolated synthetic evidence is accepted",
    )
    require(
        reference["dataset_id"] == demo["dataset_id"] == validation["dataset_id"]
        and demo["embedding"] == reference["embedding"],
        "Dataset or encoder mismatch",
    )
    counts = validation["rows"]
    require(
        len(demo["intel"]["tuning"]["actual"]) == counts["early"] + counts["late"],
        "Inconsistent tuning window",
    )
    scores = {
        "Split train / early / late / final": [
            counts["train"],
            counts["early"],
            counts["late"],
            len(demo["intel"]["final"]["actual"]),
        ]
    }
    trends(demo["dates"], scores)
    intervals(demo["intel"], scores)
    audit(demo["auditor"], validation["audit"], scores)
    for group, record in {
        **validation["tiers"],
        "care / plant / pet": validation["topics"]["care / plant / pet"],
    }.items():
        y = record["actual"]
        scores["Validation " + group] = [
            record["calibration"],
            len(y),
            coverage(y, record["global_bounds"]),
            coverage(y, record["adjusted_bounds"]),
        ]
    plans(demo, validation, scores)
    return scores


def display(values, expected):
    fields = []
    for v, ref in zip(values, expected.split(), strict=True):
        places = len(ref.rstrip("%").partition(".")[2])
        fields.append(format(v, f".{places}%" if ref.endswith("%") else f".{places}f"))
    return " ".join(fields)


def load(path):
    return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rebuild", action="store_true", help="Fit models and solve plans from scratch"
    )
    args = parser.parse_args()
    reference = load(RESULTS / "metrics.json")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    folder = RESULTS
    if args.rebuild:
        from build_replay import rebuild

        folder = OUTPUT
        rebuild(folder)
    else:
        print("Offline replay of synthetic predictions and allocations. No training or API calls.")
    scores = calculate(
        load(folder / "predictions.json"), load(folder / "validation.json"), reference
    )
    expected = reference["expected"]
    require(scores.keys() == expected.keys(), "Metric set differs from reference")
    failures = []
    print("Trend: P@10, R@10, NDCG@10, MAE, MAPE. Auditor: F1 then AUC (model, jump).")
    print("Baseline/candidate: threshold, precision, recall, F1, false positive rate.")
    print("Validation groups: calibration size, evaluation size, global and adjusted coverage.")
    print("INR: creators, spend, then demo reserve or validation value, hindsight, regret.")
    print(f"{'Metric':36} {'Recomputed':46} Check")
    for name, target in expected.items():
        actual = display(scores[name], target)
        if actual != target:
            failures.append(name)
        print(f"{name:36} {actual:46} " + ("OK" if actual == target else "EXPECTED " + target))
    out = OUTPUT / "metrics.json"
    out.write_text(
        json.dumps(
            dict(
                mode="rebuild" if args.rebuild else "replay",
                dataset_id=reference["dataset_id"],
                metrics=scores,
                expected=expected,
                mismatches=failures,
            ),
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"{len(scores) - len(failures)}/{len(scores)} rows matched. "
        "Wrote output/reproduce/metrics.json"
    )
    return int(bool(failures))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, ValueError, OSError, ImportError) as error:
        print(f"Reproduction failed: {error}", file=sys.stderr)
        sys.exit(1)
