import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import joblib
import numpy as np
import pytest
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import Holt

from ml_engine.agents.trend_scout.evaluate import (
    LastMonthFastestGrowersBaseline,
    RandomChoiceBaseline,
    origins,
    predict_at,
    score,
)
from ml_engine.agents.trend_scout.forecaster import (
    WEEK,
    Autoregression,
    DampedHolt,
    MovingAverage,
    ProphetAdapter,
    eligible,
    fit_forecasters,
    weekly_counts,
)
from ml_engine.agents.trend_scout.pipeline import run
from ml_engine.agents.trend_scout.schemas import Snapshot
from ml_engine.agents.trend_scout.topics import FrozenTopics, freeze_topics
from ml_engine.data.splits import WINDOW, DataLeakageError, Split


def test_frozen_train_only(trend_run, tmp_path):
    root, dataset, snapshot = trend_run
    model = joblib.load(root / "models/trend_scout_topics.joblib")
    train = tuple(r for r in dataset.rows if r.split == Split.TRAIN)
    assert model.train_count == len(train) == snapshot.metadata.train_count
    assert model.train_until == dataset.rows[0].t_end - 2 * WINDOW
    assert model.centroids.shape[0] == len(model.labels) >= 50
    assert all(model.labels)
    assert len(set(model.transform(train))) == len(model.labels)
    centers = model.centroids.copy()
    for split in (Split.TUNING, Split.FINAL_TEST):
        withheld = next(r for r in dataset.rows if r.split == split)
        with pytest.raises(DataLeakageError):
            freeze_topics((*train, withheld), tmp_path / "forbidden.joblib", tfidf=True)
        with pytest.raises(DataLeakageError):
            fit_forecasters((*train, withheld), model)
        assert 0 <= model.transform((withheld,))[0] < len(model.labels)
        with pytest.raises(DataLeakageError):
            model.transform(
                (
                    replace(
                        withheld, record=replace(withheld.record, data_source_type="BENCHMARK_CSV")
                    ),
                )
            )
    np.testing.assert_equal(model.centroids, centers)
    assert not (tmp_path / "forbidden.joblib").exists()


def test_exact_boundaries_and_eligibility():
    d = datetime(2025, 1, 1, 12, tzinfo=UTC)
    tick = timedelta(microseconds=1)
    times = [d - 8 * WEEK - tick, d - 8 * WEEK, *([d - tick] * 9), d, d + tick]
    counts = weekly_counts(times, d, 9)
    assert counts == [1, 1, 0, 0, 0, 0, 0, 0, 9]
    assert eligible(counts)
    assert not eligible(weekly_counts(times[:1] + times[2:], d, 9))
    assert weekly_counts(times, d + WEEK, 1) == [2]


def test_predictions_cannot_see_future_posts():
    d = datetime(2025, 1, 1, tzinfo=UTC)
    start = d - 12 * WEEK
    models = {i: {"MA8": MovingAverage(np.arange(10))} for i in range(11)}
    times = [[d - WEEK] * 10 for _ in range(10)] + [[d - WEEK] * 9]
    before = predict_at(times, start, models, d)
    assert len(before[0]) == 10
    times[0].extend([d] * 100)
    times[10].append(d + WEEK)
    assert predict_at(times, start, models, d) == before


def test_fixed_parameter_predictions_match_statsmodels():
    d = datetime(2025, 1, 1, tzinfo=UTC)
    y = np.array([5, 7, 6, 8, 9, 10, 7, 8, 9, 12, 12, 10, 9, 11, 12], dtype=float)
    holt = DampedHolt(y).predict(y, d)
    reference = Holt(y, damped_trend=True, initialization_method="estimated").fit()
    np.testing.assert_allclose(holt.forecast, reference.forecast(4))
    observed = np.append(y, [11, 10, 12])
    arima = Autoregression(y).predict(observed, d)
    fitted = ARIMA(y, order=(1, 0, 0)).fit().apply(observed, refit=False)
    expected = fitted.get_forecast(4)
    np.testing.assert_allclose(arima.forecast, expected.predicted_mean)
    np.testing.assert_allclose(
        np.column_stack([arima.lower, arima.upper]), expected.conf_int(alpha=0.2)
    )


def test_optional_prophet_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "prophet", None)
    with pytest.raises(RuntimeError, match="Install prophet"):
        ProphetAdapter(np.arange(12), datetime(2025, 1, 1, tzinfo=UTC))


def test_tuning_run_never_transforms_final_test(trend_run, tmp_path, monkeypatch):
    _, dataset, _ = trend_run
    original = FrozenTopics.transform

    def checked(self, rows):
        assert all(row.split != Split.FINAL_TEST for row in rows)
        return original(self, rows)

    monkeypatch.setattr(FrozenTopics, "transform", checked)
    end = dataset.rows[0].t_end
    dates = origins(end, Split.TUNING)
    dates[1] += timedelta(days=1)
    snapshot = run(dataset, tmp_path, tfidf=True, window=Split.TUNING, dates=dates)
    assert snapshot.metadata.origin == end - WINDOW
    assert [r.origin for r in snapshot.evaluation.dates] == dates
    with pytest.raises(ValueError, match="distinct"):
        origins(end, Split.TUNING, [dates[0]] * 5)
    with pytest.raises(DataLeakageError):
        origins(end, Split.TUNING, [*dates[:4], dates[4] + timedelta(microseconds=1)])


def test_ranking_and_volume_metrics():
    history = {1: [5] * 8, 2: [2] * 4 + [4] * 4}
    order, totals = LastMonthFastestGrowersBaseline.predict(history)
    assert order == [2, 1] and totals == {1: 20, 2: 32}
    actual = dict.fromkeys(range(11), 10)
    actual[10] = 0
    predictions = dict.fromkeys(range(11), 11)
    result = score([10, *range(9)], predictions, actual, set(range(10)))
    assert result.precision_at_10 == result.recall_at_10 == 0.9
    assert 0 < result.ndcg_at_10 < 0.9
    assert result.mae == pytest.approx(21 / 11)
    assert result.mape_percent == 10
    assert RandomChoiceBaseline.predict(actual, 1) != RandomChoiceBaseline.predict(actual, 2)


def test_corrupt_topic_reports_are_rejected(trend_run):
    _, _, snapshot = trend_run
    payload = snapshot.model_dump()
    topic = payload["topics"][0]
    for key, bad in (
        ("eligible", not topic["eligible"]),
        ("lower", [x + 1 for x in topic["forecast"]]),
        ("growth_delta", topic["growth_delta"] + 1),
        ("growth_rate", topic["growth_rate"] + 1),
    ):
        original = topic[key]
        topic[key] = bad
        with pytest.raises(ValueError):
            Snapshot.model_validate(payload)
        topic[key] = original


def test_demo_five_date_benchmark(trend_run):
    root, dataset, snapshot = trend_run
    saved = root / "artifacts/trend_scout/DEMO_SEED.json"
    assert Snapshot.model_validate_json(saved.read_bytes()) == snapshot
    assert not (saved.parent / "BENCHMARK_CSV.json").exists()
    report = snapshot.evaluation
    assert report.random_seeds == 100
    end = dataset.rows[0].t_end
    assert [r.origin for r in report.dates] == [end - WINDOW + i * WEEK for i in range(5)]
    scores = report.averages
    baselines = [scores["RandomChoiceBaseline"], scores["LastMonthFastestGrowersBaseline"]]
    assert "MA8" in scores
    assert any(
        all(
            m.precision_at_10 > b.precision_at_10
            and m.recall_at_10 > b.recall_at_10
            and m.ndcg_at_10 > b.ndcg_at_10
            and m.mae < b.mae
            and m.mape_percent < b.mape_percent
            for b in baselines
        )
        for m in (scores["ETS"], scores["ARIMA"])
    ), scores
