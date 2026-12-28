from dataclasses import replace
from datetime import timedelta
from statistics import median

import joblib
import numpy as np
import pandas as pd
import pytest
from threadpoolctl import threadpool_limits

from ml_engine.agents.influencer_intel.evaluate import evaluate
from ml_engine.agents.influencer_intel.features import FeatureBuilder, fit_caption_encoder
from ml_engine.agents.influencer_intel.model import QuantileModel, adjustment, consistency
from ml_engine.agents.influencer_intel.pipeline import run
from ml_engine.agents.influencer_intel.schemas import Snapshot
from ml_engine.data.splits import DataLeakageError, Split


@pytest.fixture(scope="module")
def artifacts(intel_run):
    root, dataset, _ = intel_run
    bundle = joblib.load(
        root / "models/influencer_intel/DEMO_SEED" / f"{dataset.dataset_id[:24]}.joblib"
    )
    topics = joblib.load(root / "models/trend_scout_topics.joblib")
    return topics, bundle


def test_future_and_simultaneous_posts_have_no_effect(intel_run, artifacts):
    _, dataset, _ = intel_run
    topics, bundle = artifacts
    first = dataset.rows[0]
    t = first.published_at

    def post(day, value, creator="one"):
        return replace(
            first,
            record=replace(
                first.record,
                creator_id=creator,
                published_at=t + timedelta(days=day),
                followers=50_000,
                performance=value,
            ),
        )

    rows = (post(0, 10), post(1, 20), post(2, 30), post(2, 40), post(2, 50, "new"), post(3, 60))
    original = FeatureBuilder(topics, bundle.encoder).build(rows)
    future = replace(
        rows[-1],
        record=replace(
            rows[-1].record, performance=10**9, followers=1, caption="Click here? #different"
        ),
    )
    changed = FeatureBuilder(topics, bundle.encoder).build((*rows[:-1], future))
    pd.testing.assert_frame_equal(
        original.inputs(True).iloc[:-1], changed.inputs(True).iloc[:-1], check_exact=True
    )
    assert original.history.usual_result.tolist() == [0, 10, 15, 15, 15, 25]
    assert original.history.lag_1.iloc[3] == 20
    assert original.draft.topic_affinity.iloc[2] == 1
    assert original.targets[2] == pytest.approx(np.log(31 / 16))
    same_time = FeatureBuilder(topics, bundle.encoder).build((*rows[:2], post(2, 10**8), *rows[3:]))
    pd.testing.assert_frame_equal(original.inputs(True).iloc[:5], same_time.inputs(True).iloc[:5])
    assert original.targets[2] != same_time.targets[2]
    assert changed.draft.iloc[-1]["cta"] == changed.draft.iloc[-1]["question"] == 1
    assert changed.draft.iloc[-1]["hashtag_count"] == 1


def test_trailing_ten_and_cold_tiers(intel_run, artifacts):
    _, dataset, _ = intel_run
    topics, bundle = artifacts
    first = dataset.rows[0]

    def post(day, value, followers, creator):
        return replace(
            first,
            record=replace(
                first.record,
                published_at=first.published_at + timedelta(days=day),
                performance=value,
                followers=followers,
                creator_id=creator,
            ),
        )

    train = tuple(post(i, i, 15000, "a") for i in range(12)) + (post(12, 9999, 300000, "b"),)
    builder = FeatureBuilder(topics, bundle.encoder)
    features = builder.build(train)
    assert features.history.iloc[11].usual_result == 5.5
    assert features.draft.iloc[11].days_since_last_post == 1
    assert features.draft.iloc[11].posts_per_30d == 11
    assert features.draft.iloc[11].scheduled_growth_slope_4w > 0
    assert features.history.iloc[11].lag_10 == 1
    tuning = builder.build(
        (post(320, 50000, 15000, "c"), post(321, 10, 15000, "d"), post(322, 1, 15000, "a"))
    )
    assert tuning.history.usual_result.tolist() == [5.5, 5.5, 6.5]
    assert tuning.draft.iloc[2].scheduled_growth_slope_4w == 0
    assert tuning.history.iloc[2].growth_slope_4w > 0
    with pytest.raises(DataLeakageError):
        builder.build(train)


def test_fit_and_calibration_guards(intel_run, artifacts):
    _, dataset, _ = intel_run
    topics, bundle = artifacts
    rows = dataset.rows[-10:]
    final = FeatureBuilder(topics, bundle.encoder).build(rows)
    with pytest.raises(DataLeakageError):
        fit_caption_encoder(rows)
    with pytest.raises(DataLeakageError):
        QuantileModel.fit(final, with_draft=False)
    with pytest.raises(DataLeakageError):
        bundle.history_only.calibrate(final)
    with pytest.raises(DataLeakageError):
        evaluate(bundle.history_only, final, Split.TRAIN)
    with pytest.raises(DataLeakageError, match="exact dataset"):
        run(replace(dataset, dataset_id="0" * 64), intel_run[0])


def test_finite_sample_rank_and_consistency():
    # ceil(0.8 * (9 + 1)) is the eighth-smallest score.
    assert adjustment(np.arange(1, 10), np.zeros((9, 3))) == 8
    assert consistency(1.1, 0.2) == "VOLATILE"
    assert consistency(0.3, 0.1) == "GROWING"
    assert consistency(0.3, -0.1) == "CONSISTENT"


def test_held_out_coverage_and_metrics(intel_run):
    root, dataset, snapshot = intel_run
    path = root / "artifacts/influencer_intel/DEMO_SEED.json"
    assert Snapshot.model_validate_json(path.read_bytes()) == snapshot
    assert not (path.parent / "BENCHMARK_CSV.json").exists()
    report = snapshot.evaluation
    assert report.train_count == dataset.report.split_counts["TRAIN"]
    for context in (report.history_only, report.with_draft):
        for split, scores in (("TUNING", context.tuning), ("FINAL_TEST", context.final_test)):
            assert scores.count == dataset.report.split_counts[split]
            assert 0.75 < scores.coverage < 0.85 and scores.in_coverage_band
            assert sum(t.count for t in scores.per_tier.values()) == scores.count
            assert scores.rmse >= scores.mae > 0
            assert set(scores.pinball_loss) == {"q10", "q50", "q90"}
            assert scores.pinball_loss["q50"] == pytest.approx(0.5 * scores.mae)


def test_serialized_models_replay_api_forecasts_and_order_all_predictions(intel_run, artifacts):
    _, dataset, snapshot = intel_run
    topics, bundle = artifacts
    with threadpool_limits(limits=1):
        builder = FeatureBuilder(topics, bundle.encoder)
        full = builder.build(dataset.rows)
        for model in (bundle.history_only, bundle.with_draft):
            lo, mid, hi = model.predict(full.inputs(model.with_draft)).T
            assert np.all((0 <= lo) & (lo <= mid) & (mid <= hi))
        latest = builder.next_posts()
        assert bundle.forecast(latest) == snapshot.forecasts
    assert len(snapshot.forecasts) == 320
    for key, forecast in snapshot.forecasts.items():
        posts = builder.creators[key].posts
        assert forecast.usual_result == median(p.performance for p in posts[-10:])
        assert forecast.width_ratio == pytest.approx(
            (forecast.pred_high - forecast.pred_low) / max(forecast.pred_median, 1)
        )
        assert len(forecast.drivers) == 5
