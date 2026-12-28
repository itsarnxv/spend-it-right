from dataclasses import replace
from datetime import UTC, datetime, timedelta
from random import Random

import numpy as np
import pytest

from ml_engine.agents.campaign_auditor.alignment import normalize
from ml_engine.agents.campaign_auditor.benchmark import (
    KINDS,
    Benchmark,
    LargestJumpBaseline,
    delete_one_third,
    donor_topics,
    spike_5x_2wk,
    topic_swap_last_5,
)
from ml_engine.agents.campaign_auditor.detectors import (
    Detectors,
    Post,
    continuity,
    topic_drift,
)
from ml_engine.agents.campaign_auditor.pipeline import cohorts
from ml_engine.agents.campaign_auditor.schemas import Snapshot
from ml_engine.data.splits import DataLeakageError, Record, SplitRow

DAY = timedelta(days=1)


def history(creator="original", topic=0, count=61, interval=2, offset=0):
    base = datetime(2024, 1, 1, tzinfo=UTC) + offset * DAY
    return tuple(
        Post(
            Record(
                creator,
                creator,
                base + i * interval * DAY,
                f"topic {topic} item {i}",
                100 + i % 3,
                5000,
                "DEMO_SEED",
            ),
            topic,
            np.eye(3)[topic],
        )
        for i in range(count)
    )


def test_spike_is_exactly_one_fortnight_and_repeatable():
    h = history()
    mutation = spike_5x_2wk(h, Random(12))
    assert mutation.stop - mutation.start == 14 * DAY
    changed = 0
    for a, b in zip(h, mutation.posts, strict=True):
        multiplier = 5 if mutation.start <= a.time < mutation.stop else 1
        assert b.record == replace(a.record, performance=a.record.performance * multiplier)
        changed += a.record != b.record
    assert changed == 7
    again = spike_5x_2wk(h, Random(12))
    assert [p.record for p in mutation.posts] == [p.record for p in again.posts]
    assert LargestJumpBaseline.score(mutation.posts) > 4.8
    assert max(p.record.performance for p in h) == 102


def test_contiguous_third_uses_elapsed_time():
    h = history()
    # Uneven density distinguishes a third of time from a third of rows.
    h = h[:12] + h[24:]
    mutation = delete_one_third(h, Random(13))
    assert mutation.stop - mutation.start == (h[-1].time - h[0].time) / 3
    assert h[0].time < mutation.start < mutation.stop < h[-1].time
    assert tuple(p for p in h if not mutation.start <= p.time < mutation.stop) == mutation.posts
    assert 0 < len(mutation.posts) < len(h)
    assert continuity(mutation.posts).score > 0.9
    assert LargestJumpBaseline.score(mutation.posts) < 1.03


def test_swap_replaces_only_five_with_unrelated_earlier_posts():
    h = history()
    donor = history("donor", 1)
    future = history("future", 2, offset=200)
    groups = donor_topics([h, donor, future])
    changed = topic_swap_last_5(h, groups, Random(2)).posts
    assert changed[:-5] == h[:-5]
    assert len({p.record.caption for p in changed[-5:]}) == 5
    eligible = {p.record.caption: p for p in donor if p.time < h[-5].time}
    for a, b in zip(h[-5:], changed[-5:], strict=True):
        source = eligible[b.record.caption]
        assert b.record == replace(
            source.record,
            creator_id=a.record.creator_id,
            creator_name=a.record.creator_name,
            published_at=a.time,
        )
        assert b.topic == 1
        np.testing.assert_array_equal(b.vector, source.vector)
    assert topic_drift(h).score == 0
    assert topic_drift(changed).score == pytest.approx(1)
    alien = tuple(
        replace(p, record=replace(p.record, data_source_type="BENCHMARK_CSV")) for p in donor
    )
    with pytest.raises(ValueError, match="same-source"):
        topic_swap_last_5(h, donor_topics([h, alien, future]), Random(2))


def test_multi_post_spike_has_quantitative_evidence():
    h = history()
    rows = tuple(SplitRow(p.record, h[-1].time + 120 * DAY) for p in h)
    altered = spike_5x_2wk(h, Random(12)).posts
    detector = Detectors().fit(rows, [h])
    normal, changed = detector.signals([h, altered])
    assert changed.spike.score > 0.5 > normal.spike.score
    assert "Isolation Forest" in changed.spike.evidence
    assert "local outlier factor" in changed.spike.evidence
    assert "14 days" in changed.spike.evidence
    assert changed.explain(0.8).integrity_flags[0].code == "ABNORMAL_SPIKE"


def test_creator_cohorts_and_split_guards():
    training = {str(i): history(str(i)) for i in range(20)}
    reference, calibration, test = cohorts(training, 42)
    assert len(set(reference) | set(calibration) | set(test)) == 20
    assert len(reference) + len(calibration) + len(test) == 20
    assert cohorts(training, 42)[2] == test
    h = training["0"]
    final = tuple(SplitRow(p.record, h[-1].time) for p in h)
    with pytest.raises(DataLeakageError):
        Benchmark.fit(reference, calibration, final, 42)
    with pytest.raises(DataLeakageError):
        Detectors().fit(final, [h])


def test_mixed_benchmark_beats_largest_jump_and_publishes_originals(auditor_run):
    root, dataset, snapshot = auditor_run
    saved = root / "artifacts/campaign_auditor/DEMO_SEED.json"
    assert Snapshot.model_validate_json(saved.read_bytes()) == snapshot
    assert not (saved.parent / "BENCHMARK_CSV.json").exists()
    report = snapshot.evaluation
    assert report.dataset_id == dataset.dataset_id
    assert report.reference_creators + report.calibration_creators + report.held_out_creators == 320
    assert set(report.per_alteration) == set(KINDS)
    assert (
        report.overall.original_count
        == report.overall.altered_count
        == 3 * report.held_out_creators
    )
    for name, case in report.per_alteration.items():
        assert case.original_count == case.altered_count == report.held_out_creators
        if name != "SPIKE_5X_2WK":
            assert case.campaign_auditor.roc_auc > case.largest_jump_baseline.roc_auc
    a, b = report.overall.campaign_auditor, report.overall.largest_jump_baseline
    assert a.f1 > b.f1 and a.roc_auc > b.roc_auc
    original = {}
    for row in dataset.rows:
        original.setdefault(row.record.creator_id, []).append(normalize(row.record.caption))
    assert {k: p.captions for k, p in snapshot.profiles.items()} == original
    for profile in snapshot.profiles.values():
        assert 0 <= profile.integrity.trust_risk_score <= 1
        if profile.integrity.trust_status != "TRUSTED":
            assert profile.integrity.integrity_flags
