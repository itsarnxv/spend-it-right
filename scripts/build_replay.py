"""Recreate the synthetic evaluation evidence. Only imported for --rebuild."""

import json
import os
import sys
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def save(path, obj):
    path.write_text(
        json.dumps(obj, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


def validation(folder):
    from ml_engine.scripts.evaluate_validation_suite import evaluate

    rows = {}
    report = evaluate(None, capture=rows)
    rows.update(dataset_id=report["dataset_id"], rows=report["rows"], source=report["source"])
    save(folder / "validation.json", rows)


def stress():
    """Mirror the independent 20-budget fixture in tests/ml/test_planner.py."""
    from ml_engine.planner.optimizer import Candidate, Weights, solve
    from ml_engine.planner.pricing import price_per_post

    rng = Random(42)
    pool = []
    for i in range(60):
        followers = rng.choice([9000, 10000, 60000, 300000, 2000000])
        mid = rng.randint(10, 90000)
        pool.append(
            Candidate(
                str(i), followers, price_per_post(followers), mid / 2, mid, mid * 2, 0.01, 0.1
            )
        )
    weights = Weights(risk=0.1, trust=10, growth=10)
    budgets = [1000000, 600000, 200000] + [rng.randint(100000, 2000000) for _ in range(17)]
    return dict(
        pool={c.creator_id: [c.followers, c.price, c.exclusion] for c in pool},
        plans={str(b): solve(pool, b, weights).posts for b in budgets},
    )


def benchmark(folder):
    from backend.app.services import planner
    from ml_engine.agents.campaign_auditor import pipeline as auditor
    from ml_engine.agents.influencer_intel import pipeline as intel
    from ml_engine.agents.influencer_intel.features import tier
    from ml_engine.agents.trend_scout import pipeline as trend
    from ml_engine.agents.trend_scout.forecaster import WEEK, weekly_counts
    from ml_engine.data.ingest import read_csv
    from ml_engine.data.synthetic_benchmark import generate_csv
    from ml_engine.planner.explainer import Optimize
    from ml_engine.planner.optimizer import solve
    from ml_engine.planner.tune_weights import BUDGETS, run

    data = read_csv(generate_csv(), demo=True)
    raw = dict(source="DEMO_SEED", dataset_id=data.dataset_id, dates={}, intel={})

    def forecasts(times, predictions):
        for when, (previous, models) in predictions.items():
            keys = sorted(previous)
            raw["dates"][when.isoformat()] = dict(
                topics=keys,
                previous=[previous[i] for i in keys],
                actual=[sum(weekly_counts(times[i], when + 4 * WEEK, 4)) for i in keys],
                models={
                    k: [list(order[:10]), [totals[i] for i in keys]]
                    for k, (order, totals) in models.items()
                },
            )

    def intervals(bundle, tuning, test):
        for name, batch in [("tuning", tuning), ("final", test)]:
            record = dict(
                actual=batch.results.tolist(),
                tiers=[tier(row.record.followers) for row in batch.rows],
            )
            for mode in ("history_only", "with_draft"):
                model = getattr(bundle, mode)
                record[mode] = model.predict(batch.inputs(model.with_draft)).tolist()
            raw["intel"][name] = record

    def risks(model, scores, jump):
        raw["auditor"] = dict(
            scores=scores.tolist(),
            jump=jump.tolist(),
            threshold=model.auditor_threshold,
            jump_threshold=model.baseline_threshold,
        )

    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        print("Training MiniLM-based topics and forecasting five origins", flush=True)
        raw["embedding"] = trend.run(data, base, capture=forecasts).metadata.embedding
        print("Training and calibrating CatBoost", flush=True)
        intel.run(data, base, capture=intervals)
        print("Scoring held-out histories", flush=True)
        auditor.run(data, base, capture=risks)
        print("Searching 27 weight triples and solving three budgets", flush=True)
        catalog = run(data, base)
        old = planner.REPORTS
        try:
            planner.REPORTS = base / "artifacts"
            brief = dict(target_topics=["gaming headset"], target_audience="gamers")
            pool, validation, _ = planner.pool(Optimize(budget=1000000, brief=brief), "DEMO_SEED")
        finally:
            planner.REPORTS = old
        raw["pool"] = {c.creator_id: [c.followers, c.price, c.exclusion] for c in pool}
        raw["plans"] = {str(b): solve(pool, b, validation.winner.weights).posts for b in BUDGETS}
        raw["trials"] = catalog.validation.model_dump(mode="json")["trials"]
        raw["outcome_count"] = validation.outcome_count
    raw["stress"] = stress()
    save(folder / "predictions.json", raw)


def rebuild(folder):
    validation(folder)
    benchmark(folder)
