"""Offline diagnostics. No deployment, FINAL_TEST evaluation or artifact replacement."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from threadpoolctl import threadpool_limits

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ml_engine.agents.campaign_auditor import benchmark as bench
from ml_engine.agents.campaign_auditor.pipeline import cohorts, histories
from ml_engine.agents.influencer_intel.features import FeatureBuilder, fit_caption_encoder, tier
from ml_engine.agents.influencer_intel.model import QuantileModel, adjustment
from ml_engine.agents.trend_scout.topics import freeze_topics
from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import WINDOW, Split
from ml_engine.data.synthetic_benchmark import generate_csv
from ml_engine.planner.optimizer import CAP, DECAY, MEGA, solve
from ml_engine.planner.tune_weights import BUDGETS, replay, validate

ROOT = Path(__file__).resolve().parents[2]


def partition(rows):
    start = rows[0].t_end - 2 * WINDOW
    origin = start + timedelta(days=28)
    train = tuple(r for r in rows if r.split == Split.TRAIN)
    early = tuple(r for r in rows if r.split == Split.TUNING and r.published_at < origin)
    late = tuple(r for r in rows if r.split == Split.TUNING and r.published_at >= origin)
    if not train or len(early) < 4 or not late:
        raise ValueError("Insufficient TRAIN or early/late TUNING observations")
    return train, early, late, origin


def coverage(train, early, late, topics, public, capture=None):
    builder = FeatureBuilder(topics, fit_caption_encoder(train))
    model = QuantileModel.fit(builder.build(train), with_draft=False)
    cal = builder.build(early)
    valid = builder.build(late)
    calibrated = model.calibrate(cal)
    baseline = calibrated.predict(valid.history)
    estimates = model._log_quantiles(cal.history)

    def groups(name, labels, keys):
        labels = np.array(labels)
        rows = []
        for key in keys:
            mask = labels[len(early) :] == key
            fit = labels[: len(early)] == key
            n = int(fit.sum())
            m = int(mask.sum())
            record = dict(group=str(key), calibration=n, validation=m, fallback=n < 20)
            if m:
                actual = valid.results[mask]

                def measure(pred, actual=actual):
                    return float(np.mean((actual >= pred[:, 0]) & (actual <= pred[:, 2])))

                adjusted = baseline[mask]
                if n >= 20:
                    from dataclasses import replace

                    q = adjustment(cal.targets[fit], estimates[fit])
                    adjusted = replace(model, q_hat=q).predict(valid.history.loc[mask])
                old, new = measure(baseline[mask]), measure(adjusted)
                if capture is not None:
                    label = topics.labels[int(key)] if name == "topics" else str(key)
                    capture.setdefault(name, {})[label] = dict(
                        calibration=n,
                        actual=actual.tolist(),
                        global_bounds=baseline[mask][:, [0, 2]].tolist(),
                        adjusted_bounds=adjusted[:, [0, 2]].tolist(),
                    )
                record.update(
                    global_coverage=old,
                    mondrian_coverage=new,
                    global_flag=not 0.75 <= old <= 0.85,
                    mondrian_flag=not 0.75 <= new <= 0.85,
                    improved=abs(new - 0.8) < abs(old - 0.8),
                )
            if name == "topics" and not public:
                record["group"] = topics.labels[int(key)]
            rows.append(record)
        return rows

    ids = topics.transform(early + late)
    return dict(
        tiers=groups(
            "tiers",
            [tier(r.record.followers) for r in early + late],
            ["NANO", "MICRO", "MID", "MACRO", "MEGA"],
        ),
        topics=groups("topics", ids, [k for k, _ in Counter(ids[: len(early)]).most_common(8)]),
    )


def integrity(train, early, late, topics, capture=None):
    original = histories(train, topics)
    ref, cal, held = cohorts(original, 42)
    fit = tuple(r for r in train if r.record.creator_id in ref or r.record.creator_id in cal)
    model = bench.Benchmark.fit(ref, cal, fit, 42)
    donors = bench.donor_topics(ref.values())
    for k, h in histories(early + late, topics).items():
        original[k] = original.get(k, ()) + h

    # Independent identities for proposing a threshold and scoring it.
    def sample(keys, seed):
        base = [original[k] for k in keys]
        copies = bench.challenges(base, donors, seed)
        scores = model.calibration.predict(model.detectors.signals(copies))
        return len(base), scores, copies

    mid = len(held) // 2
    n, s, _ = sample(held[:mid], 43)
    idx, y = bench.paired_indices(n, range(3))
    proposal = bench.best_threshold(y, s[idx])
    n, s, h = sample(held[mid:], 44)

    def assess(t):
        def metrics(kinds):
            idx, y = bench.paired_indices(n, kinds)
            return bench.metrics(y, s[idx], t).model_dump()

        return dict(
            threshold=t,
            false_positive_rate=float(np.mean(s[:n] >= t)),
            overall=metrics(range(3)),
            attacks={
                key: metrics([k])
                for k, key in enumerate(["5x_spike", "deleted_gap", "topic_drift"])
            },
        )

    base, candidate = assess(model.auditor_threshold), assess(proposal)
    if capture is not None:
        capture["audit"] = dict(
            scores=s.tolist(), baseline=float(model.auditor_threshold), candidate=float(proposal)
        )
    keep = (
        candidate["overall"]["f1"] > base["overall"]["f1"]
        and candidate["false_positive_rate"] <= base["false_positive_rate"]
        and candidate["attacks"]["5x_spike"]["recall"] >= base["attacks"]["5x_spike"]["recall"]
    )
    missed = Counter()
    for i in range(n):
        if s[i + n] < model.auditor_threshold:
            changed = sum(
                a.record.performance != b.record.performance
                for a, b in zip(h[i], h[i + n], strict=True)
            )
            missed[str(changed)] += 1
    return dict(
        held_out=n,
        baseline=base,
        candidate=candidate,
        prefer_candidate=keep,
        missed_spikes_by_changed_post_count=dict(missed),
    )


def verify_plan(plan, budget, pool):
    posts = plan.posts
    checks = [
        all(1 <= n <= 3 for n in posts.values()),
        len(posts) >= 4,
        sum(pool[k].followers >= MEGA for k in posts) <= 2,
        all(pool[k].price * n <= CAP for k, n in posts.items()),
        sum(pool[k].price * n for k, n in posts.items()) == plan.spend <= budget,
    ]
    if not all(checks) or any(pool[k].exclusion for k in posts):
        raise ValueError(f"Invalid allocation for {budget}: {checks}")
    return sum(checks)


def regret(train, early, late, topics, origin, dataset_id, capture=None):
    split = origin - timedelta(days=14)
    first = tuple(r for r in early if r.published_at < split)
    second = tuple(r for r in early if r.published_at >= split)
    if len(first) < 4 or not second:
        raise ValueError("Need observations in both early tuning fortnights")
    search = validate(replay(train, first, topics, split), second, split, dataset_id)
    weights = search.winner.weights
    pool = replay(train, early, topics, origin)
    index = {c.creator_id: c for c in pool}
    actual = defaultdict(lambda: [0, 0, 0])
    seen = Counter()
    for r in late:
        uid = r.record.creator_id
        if seen[uid] < 3:
            actual[uid][seen[uid]] = r.record.performance
            seen[uid] += 1
    outcomes = {k: actual[k] for k in index}
    if capture is not None:
        capture["trials"] = search.model_dump(mode="json")["trials"]
        capture["pool"] = {
            k: [c.followers, c.price, c.exclusion, outcomes[k]] for k, c in index.items()
        }
        capture["plans"] = {}
    result = []
    for budget in BUDGETS:
        plan = solve(pool, budget, weights)
        oracle = solve(pool, budget, weights, realized=outcomes)
        checks = verify_plan(plan, budget, index)
        verify_plan(oracle, budget, index)
        if capture is not None:
            capture["plans"][str(budget)] = dict(plan=plan.posts, oracle=oracle.posts)

        def value(p):
            return sum(DECAY[j] * outcomes[k][j] for k, n in p.posts.items() for j in range(n))

        a, b = value(plan), value(oracle)
        if b + 1e-6 < a:
            raise ValueError("Oracle objective below feasible plan")
        result.append(
            dict(
                budget=budget,
                spend=plan.spend,
                creators=len(plan.posts),
                checks=checks,
                planned=a,
                oracle=b,
                regret=b - a,
                ratio=(b - a) / b if b else None,
            )
        )
    return dict(weights=weights.model_dump(), budgets=result)


@threadpool_limits.wrap(limits=1)
def evaluate(path, *, capture=None):
    if capture is not None and path is not None:
        raise ValueError("Prediction export is limited to synthetic validation")
    dataset = read_csv(path if path else generate_csv(), demo=path is None)
    if not dataset.report.valid:
        raise ValueError("CSV validation failed: " + ", ".join(dataset.report.errors))
    train, early, late, origin = partition(dataset.rows)
    with TemporaryDirectory() as folder:
        topics = freeze_topics(train, Path(folder) / "topics.joblib", tfidf=True)
        print("Computing coverage", flush=True)
        groups = coverage(train, early, late, topics, path is not None, capture)
        print("Evaluating integrity challenges", flush=True)
        audit = integrity(train, early, late, topics, capture)
        print("Replaying OR-Tools plans", flush=True)
        plans = regret(train, early, late, topics, origin, dataset.dataset_id, capture)
    return dict(
        source="BENCHMARK_CSV" if path else "SYNTHETIC_VALIDATION",
        dataset_id=dataset.dataset_id,
        origin=origin.isoformat(),
        end_exclusive=(origin + timedelta(days=28)).isoformat(),
        rows=dict(train=len(train), early=len(early), late=len(late)),
        coverage=groups,
        auditor=audit,
        planner=plans,
    )


def markdown(d):
    lines = [
        "# Validation diagnostics",
        "",
        f"**{d['source']}** · Dataset `{d['dataset_id']}`",
        "",
        f"Validation runs from {d['origin']} inclusive to {d['end_exclusive']} exclusive.",
        f"TRAIN has {d['rows']['train']:,} posts. The first 28 days of TUNING supply "
        f"{d['rows']['early']:,} calibration posts and the last 28 supply "
        f"{d['rows']['late']:,} evaluation posts. FINAL_TEST stays sealed.",
        "This CPU diagnostic fits TF-IDF/SVD topics on TRAIN in a temporary folder. "
        "It leaves the published MiniLM artifacts untouched.",
        "",
        "## Influencer Intel",
        "",
        "History-only CatBoost. Each row compares global CQR to calibration within "
        "that group. Fewer than 20 calibration rows use the global correction. "
        "Topics are the eight most common in early TUNING. Flags mark coverage "
        "outside 75–85%. Small groups can vary sharply.",
        "",
        "| Tier or topic | Calibration | Validation | Global | Mondrian | Closer to 80% |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for rows in d["coverage"].values():
        for row in rows:

            def cell(name, r=row):
                if not r["validation"]:
                    return "No rows"
                return f"{r[name + '_coverage']:.2%}" + (" ⚠" if r[name + "_flag"] else "")

            better = "Fallback" if row["fallback"] else "Yes" if row.get("improved") else "No"
            label = row["group"].replace("|", "/")
            lines.append(
                f"| {label} | {row['calibration']} | {row['validation']} | "
                f"{cell('global')} | {cell('mondrian')} | {better} |"
            )
    a = d["auditor"]
    lines.extend(
        [
            "",
            "## Campaign Auditor",
            "",
            f"{a['held_out']} held-out creator histories per alteration, each paired with its "
            "original. Inputs end before FINAL_TEST. A disjoint creator cohort proposes the "
            "alternative threshold. These are simulated alterations.",
            "",
            "| Threshold | Attack | Precision | Recall | F1 | False positive rate |",
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for name in ("baseline", "candidate"):
        v = a[name]
        for key, r in dict(v["attacks"], overall=v["overall"]).items():
            lines.append(
                f"| {name} {v['threshold']:.4f} | {key} | {r['precision']:.2%} | "
                f"{r['recall']:.2%} | {r['f1']:.2%} | {v['false_positive_rate']:.2%} |"
            )
    missed = a["missed_spikes_by_changed_post_count"]
    lines.extend(
        [
            "",
            "Missed baseline spikes by affected post count. "
            + (
                ", ".join(f"{k} affected → {v} missed" for k, v in sorted(missed.items())) or "None"
            ),
            "",
            (
                "Candidate meets the diagnostic criteria."
                if a["prefer_candidate"]
                else "Retain the baseline."
            )
            + " Require higher overall F1, no higher false-positive "
            "rate and no lower spike recall. No published thresholds changed.",
            "",
            "## Budget regret",
            "",
            "Weights are selected by replaying the second fortnight using only the first "
            "for calibration. After recalibration on both fortnights the solver receives "
            "no validation outcomes. Each plan and hindsight optimum obey the same caps "
            "on post count, creator spend, mega creators and budget, plus the creator minimum.",
            "Results use the first three performance observations per creator with the "
            "planner’s 1/0.85/0.70 decay. Missing slots count as zero. The oracle knows "
            "future posting availability. These are offline proxies, not campaign lift.",
            "",
            "| Budget INR | Spend | Creators | Checks | Planned outcome | Oracle | Gap | Regret |",
            "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in d["planner"]["budgets"]:
        ratio = "Undefined" if r["ratio"] is None else f"{r['ratio']:.2%}"
        lines.append(
            f"| {r['budget']:,} | {r['spend']:,} | {r['creators']} | "
            f"{r['checks']}/5 | {r['planned']:,.2f} | {r['oracle']:,.2f} | "
            f"{r['regret']:,.2f} | {ratio} |"
        )
    lines.extend(["", "[Machine-readable results](VALIDATION_DIAGNOSTICS.json)", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    data = evaluate(args.csv)
    docs = ROOT / "docs"
    output = docs / "VALIDATION_DIAGNOSTICS"
    output.with_suffix(".json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    output.with_suffix(".md").write_text(markdown(data), encoding="utf8")
    print(data["source"], "diagnostics written to", docs)


if __name__ == "__main__":
    main()
