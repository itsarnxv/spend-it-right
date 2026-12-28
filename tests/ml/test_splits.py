from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta

import pytest

from ml_engine.data.splits import DataLeakageError, Record, Split, SplitGuard, partition

END = datetime(2025, 1, 31, 15, 20, tzinfo=UTC)
WINDOW = timedelta(days=56)
TICK = timedelta(microseconds=1)


def record(age):
    return Record("c1", "Creator", END - age, "caption", 0, 0, "BENCHMARK_CSV")


def test_exact_windows_and_immutable_labels():
    rows = partition(
        record(age)
        for age in (
            WINDOW,
            2 * WINDOW + TICK,
            timedelta(0),
            WINDOW + TICK,
            2 * WINDOW,
            WINDOW - TICK,
        )
    )
    assert [r.split for r in rows] == [
        Split.FINAL_TEST,
        Split.TRAIN,
        Split.FINAL_TEST,
        Split.TUNING,
        Split.TUNING,
        Split.FINAL_TEST,
    ]
    train, tuning, final = [[r.published_at for r in rows if r.split == s] for s in Split]
    assert max(train) < min(tuning) == END - 2 * WINDOW
    assert max(tuning) < min(final) == END - WINDOW
    assert max(final) == END
    with pytest.raises(FrozenInstanceError):
        rows[0].t_end = END + WINDOW


def test_fit_checks_the_entire_input_before_invoking_estimator():
    class Recorder:
        calls = 0

        def fit(self, rows):
            self.calls += 1
            return rows

    estimator = Recorder()
    guard = SplitGuard(estimator)
    train, tuning, final = partition([record(3 * WINDOW), record(2 * WINDOW), record(timedelta(0))])
    with pytest.raises(DataLeakageError, match="FINAL_TEST"):
        guard.fit(iter([train, final]))
    with pytest.raises(DataLeakageError, match="TUNING"):
        guard.fit([train, tuning])
    with pytest.raises(DataLeakageError):
        guard.fit([final.record])
    with pytest.raises(DataLeakageError):
        guard.fit([train, replace(train, t_end=END + TICK)])
    assert estimator.calls == 0
    assert guard.fit([train]) == (train.record,)
    assert estimator.calls == 1


def test_repartition_and_mixing_are_blocked():
    row = record(WINDOW)
    with pytest.raises(DataLeakageError):
        partition([row, replace(row, data_source_type="DEMO_SEED")])
    with pytest.raises(DataLeakageError):
        partition(partition([row]))
    with pytest.raises(ValueError):
        partition([])
