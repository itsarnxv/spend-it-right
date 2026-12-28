"""Replay a campaign inside TUNING, then separately publish latest creator metadata."""

import argparse
from collections import Counter, defaultdict
from datetime import timedelta
from itertools import product
from pathlib import Path
from statistics import fmean, median
from tempfile import TemporaryDirectory

from threadpoolctl import threadpool_limits

from ml_engine.agents.campaign_auditor.benchmark import Benchmark
from ml_engine.agents.campaign_auditor.pipeline import cohorts, histories
from ml_engine.agents.influencer_intel.features import FeatureBuilder, fit_caption_encoder
from ml_engine.agents.influencer_intel.model import QuantileModel
from ml_engine.agents.influencer_intel.pipeline import _load_topics
from ml_engine.agents.trend_scout.forecaster import (
    WEEK,
    eligible,
    fit_forecasters,
    growth,
    weekly_counts,
)
from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import WINDOW, DataLeakageError, Split, SplitGuard

from .catalog import Catalog, Identity, Trial, Validation
from .optimizer import DECAY, Candidate, Weights, solve
from .pricing import price_per_post

BUDGETS = [200_000, 600_000, 1_000_000]


def identities(groups):
    return {
        key: Identity(
            followers=h[-1].record.followers,
            topic_id=Counter(p.topic for p in h).most_common(1)[0][0],
        )
        for key, h in groups.items()
    }


def replay(train, early, topics, origin):
    """Recompute each signal before the evaluation horizon, including CQR calibration."""
    SplitGuard.training_rows(train)
    if any(r.split != Split.TUNING or r.published_at >= origin for r in early):
        raise DataLeakageError("Calibration must precede the replay origin")
    builder = FeatureBuilder(topics, fit_caption_encoder(train))
    predictor = QuantileModel.fit(builder.build(train), with_draft=False)
    predictor = predictor.calibrate(builder.build(early))
    frame = builder.next_posts()
    predictions = dict(zip(frame.index, predictor.predict(frame), strict=True))

    grouped = histories(train, topics)
    reference, calibration, _ = cohorts(grouped, 42)
    selected = set(reference) | set(calibration)
    fit_rows = tuple(r for r in train if r.record.creator_id in selected)
    auditor = Benchmark.fit(reference, calibration, fit_rows, 42)
    for key, tail in histories(early, topics).items():
        grouped[key] = grouped.get(key, ()) + tail
    observed = {key: h for key, h in grouped.items() if len(h) >= 6}
    signals = auditor.detectors.signals(list(observed.values()))
    risk = dict(zip(observed, auditor.calibration.predict(signals), strict=True))

    arima = fit_forecasters(train, topics)
    times = defaultdict(list)
    for h in grouped.values():
        for p in h:
            times[p.topic].append(p.time)
    rates = {}
    for topic, models in arima.items():
        y = weekly_counts(sorted(times[topic]), origin, (origin - train[0].published_at) // WEEK)
        rates[topic] = (
            growth(models["ARIMA"].predict(y, origin).total, sum(y[-4:])) if eligible(y) else 0
        )
    return [
        Candidate(
            key,
            i.followers,
            price_per_post(i.followers),
            *predictions[key],
            risk[key],
            rates[i.topic_id],
            topics.labels[i.topic_id],
        )
        for key, i in identities(observed).items()
    ]


def validate(candidates, outcomes, origin, dataset_id, budgets=BUDGETS):
    """Observed performance per INR and regret against a feasible hindsight allocation."""
    if not outcomes:
        raise ValueError("No later TUNING observations to score")
    end = outcomes[0].t_end
    source = outcomes[0].record.data_source_type
    if not end - 2 * WINDOW < origin < end - WINDOW or any(
        r.split != Split.TUNING
        or r.published_at < origin
        or r.t_end != end
        or r.record.data_source_type != source
        for r in outcomes
    ):
        raise DataLeakageError("Only post-origin outcomes from one TUNING period are allowed")
    observed = defaultdict(list)
    for r in sorted(outcomes, key=lambda r: r.published_at):
        observed[r.record.creator_id].append(r.record.performance)
    # Unpublished slots deliver zero. Never discard creators based on future availability.
    actual = {c.creator_id: (observed[c.creator_id] + [0] * 3)[:3] for c in candidates}
    oracle = {
        b: solve(candidates, b, Weights(risk=0, trust=0, growth=0), realized=actual).objective
        for b in budgets
    }
    level = median(c.median for c in candidates)
    trials = []
    for risk, trust, trend in product((0, 0.25, 0.5), (0, 0.5, 1), (0, 0.25, 0.5)):
        w = Weights(risk=risk, trust=level * trust, growth=level * trend)
        returns, regrets = [], []
        for b, best in oracle.items():
            plan = solve(candidates, b, w)
            value = sum(
                DECAY[k] * actual[key][k] for key, n in plan.posts.items() for k in range(n)
            )
            returns.append(value / plan.spend)
            regrets.append(max(0, best - value) / max(1, best))
        trials.append(
            Trial(weights=w, mean_roi=fmean(returns), mean_relative_regret=fmean(regrets))
        )
    return Validation(
        dataset_id=dataset_id,
        data_source_type=source,
        as_of=end,
        split="TUNING",
        origin=origin,
        end_exclusive=end - WINDOW,
        budgets=budgets,
        trials=trials,
        outcome_count=len(outcomes),
        winner=min(trials, key=lambda t: (t.mean_relative_regret, -t.mean_roi)),
    )


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        file = Path(temp) / path.name
        file.write_text(data.model_dump_json(indent=2), encoding="utf-8")
        file.replace(path)


def run(dataset, root: Path):
    if not dataset.report.valid or not dataset.dataset_id or not dataset.rows:
        raise ValueError("Expected a validated CSV")
    train = tuple(r for r in dataset.rows if r.split == Split.TRAIN)
    SplitGuard.training_rows(train)
    tuning = tuple(r for r in dataset.rows if r.split == Split.TUNING)
    origin = train[0].t_end - 2 * WINDOW + timedelta(days=14)
    early = tuple(r for r in tuning if r.published_at < origin)
    outcomes = tuple(r for r in tuning if r.published_at >= origin)
    topics = _load_topics(root, dataset, train)
    with threadpool_limits(limits=1):
        candidates = replay(train, early, topics, origin)
        result = validate(candidates, outcomes, origin, dataset.dataset_id)
        directory = root / "models"
        if result.data_source_type == "BENCHMARK_CSV":
            directory = directory / result.data_source_type / result.dataset_id
        publish(directory / "planner_weights.json", result)
        # Only after weights are locked, add latest metadata for serving.
        current = identities(histories(dataset.rows, topics))
    data = Catalog(validation=result, embedding=topics.embedding, creators=current)
    publish(root / "artifacts" / "planner" / f"{result.data_source_type}.json", data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    dataset = read_csv(args.csv, demo=args.demo)
    result = run(dataset, args.root)
    print(result.validation.winner.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
