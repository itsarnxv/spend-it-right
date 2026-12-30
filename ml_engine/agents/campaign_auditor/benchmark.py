"""Paired synthetic challenges. All mutations are immutable, in-memory copies."""

import random
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import chain

import numpy as np
from sklearn.metrics import precision_recall_curve, precision_recall_fscore_support, roc_auc_score

from ml_engine.data.splits import DataLeakageError, SplitGuard

from .detectors import DAY, Detectors, History, RiskCalibration, cosine_distance
from .schemas import Alteration, Comparison, Metrics

KINDS = ("SPIKE_5X_2WK", "DELETE_ONE_THIRD", "TOPIC_SWAP_LAST_5")


@dataclass(frozen=True)
class Mutation:
    kind: Alteration
    posts: History
    start: datetime
    stop: datetime


def spike_5x_2wk(history: History, rng: random.Random) -> Mutation:
    duration = 14 * DAY
    room = history[-1].time - history[0].time - duration
    if room.total_seconds() < 0:
        raise ValueError("Need a full fortnight")
    for _ in range(100):
        start = history[0].time + room * rng.random()
        stop = start + duration
        if any(start <= p.time < stop and p.record.performance for p in history):
            return Mutation(
                KINDS[0],
                tuple(
                    replace(p, record=replace(p.record, performance=p.record.performance * 5))
                    if start <= p.time < stop
                    else p
                    for p in history
                ),
                start,
                stop,
            )
    raise ValueError("No nonzero result in sampled fortnights")


def delete_one_third(history: History, rng: random.Random) -> Mutation:
    third = (history[-1].time - history[0].time) / 3
    for _ in range(100):
        start = history[0].time + 2 * third * rng.random()
        stop = start + third
        kept = tuple(p for p in history if not start <= p.time < stop)
        if history[0].time < start and stop < history[-1].time and 6 <= len(kept) < len(history):
            return Mutation(KINDS[1], kept, start, stop)
    raise ValueError("No eligible internal third of the timeline")


def donor_topics(histories):
    groups = defaultdict(list)
    for p in chain.from_iterable(histories):
        groups[p.topic].append(p)
    return groups


def topic_swap_last_5(history: History, donors, rng: random.Random) -> Mutation:
    """Resample whole observations, retaining the recipient's identity and publication slots."""
    if len(history) < 6:
        raise ValueError("Need a historical reference before the last five posts")
    start = history[-5].time
    original = history[0].record
    seen = {p.topic for p in history}
    centroid = np.mean([p.vector for p in history[:-5]], axis=0)
    candidates = []
    for topic, group in donors.items():
        if topic in seen:
            continue
        pool = [
            p
            for p in group
            if p.time < start
            and p.record.creator_id != original.creator_id
            and p.record.data_source_type == original.data_source_type
        ]
        if len(pool) >= 5:
            distance = cosine_distance(centroid, np.mean([p.vector for p in pool], axis=0))
            if distance > 1e-6:
                candidates.append((distance, topic, pool))
    if not candidates:
        raise ValueError("Need five earlier posts from an unrelated, same-source topic")
    # Sample from the most distant fifth of topics absent from the original history.
    candidates.sort(reverse=True)
    _, _, pool = rng.choice(candidates[: max(1, len(candidates) // 5)])
    changed = tuple(
        replace(
            p,
            record=replace(
                p.record,
                creator_id=original.creator_id,
                creator_name=original.creator_name,
                published_at=slot.time,
            ),
        )
        for p, slot in zip(rng.sample(pool, 5), history[-5:], strict=True)
    )
    return Mutation(KINDS[2], history[:-5] + changed, start, history[-1].time)


class LargestJumpBaseline:
    @staticmethod
    def score(history: History) -> float:
        """Maximum consecutive ratio or adjacent 14-day mean ratio, no other signals."""
        results = np.array([p.record.performance for p in history], dtype=float)
        single = np.max(results[1:] / np.maximum(1, results[:-1]))
        days = np.array([(p.time - history[0].time) / DAY for p in history])
        a = np.searchsorted(days, days - 28, side="right")
        b = np.searchsorted(days, days - 14, side="right")
        c = np.searchsorted(days, days, side="right")
        sums = np.r_[0, np.cumsum(results)]
        earlier = (sums[b] - sums[a]) / np.maximum(1, b - a)
        recent = (sums[c] - sums[b]) / (c - b)
        ratios = np.where(b > a, recent / np.maximum(1, earlier), 0)
        return float(max(single, ratios.max()))


def challenges(histories, donors, seed):
    rng = random.Random(seed)
    groups = {kind: [] for kind in KINDS}
    for h in histories:
        groups[KINDS[0]].append(spike_5x_2wk(h, rng).posts)
        groups[KINDS[1]].append(delete_one_third(h, rng).posts)
        groups[KINDS[2]].append(topic_swap_last_5(h, donors, rng).posts)
    return [*histories, *chain.from_iterable(groups.values())]


def paired_indices(n, kinds):
    # Evaluate the original once per paired challenge, with equal class weights.
    pairs = [(i, n * (k + 1) + i) for k in kinds for i in range(n)]
    return np.array(pairs).ravel(), np.tile([0, 1], len(pairs))


def best_threshold(labels, scores):
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
    return float(thresholds[np.argmax(f1[:-1])])


def metrics(labels, scores, threshold):
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, scores >= threshold, average="binary", zero_division=0
    )
    return Metrics(precision=precision, recall=recall, f1=f1, roc_auc=roc_auc_score(labels, scores))


@dataclass(frozen=True)
class Benchmark:
    detectors: Detectors
    calibration: RiskCalibration
    auditor_threshold: float
    baseline_threshold: float
    fitted_creators: frozenset[str]

    @classmethod
    def fit(cls, reference, calibration, rows, seed):
        # Validate both cohorts before any augmentation or estimation.
        records = SplitGuard.training_rows(rows)
        if set(reference) & set(calibration):
            raise DataLeakageError("Reference and calibration creators overlap")
        expected = {p.record for h in [*reference.values(), *calibration.values()] for p in h}
        if expected != set(records):
            raise DataLeakageError("Calibration and reference must use guarded TRAIN histories")
        train = tuple(r for r in rows if r.record.creator_id in reference)
        detectors = Detectors().fit(train, list(reference.values()))
        copies = challenges(list(calibration.values()), donor_topics(reference.values()), seed)
        signals = detectors.signals(copies)
        idx, y = paired_indices(len(calibration), range(3))
        risk = RiskCalibration().fit([signals[i] for i in idx], y)
        auditor = risk.predict(signals)
        baseline = np.array([LargestJumpBaseline.score(h) for h in copies])
        return cls(
            detectors,
            risk,
            best_threshold(y, auditor[idx]),
            best_threshold(y, baseline[idx]),
            frozenset(r.creator_id for r in records),
        )

    def compare(self, held_out, donors, seed, *, capture=None):
        if any(p.record.creator_id in self.fitted_creators for h in held_out for p in h):
            raise DataLeakageError(
                "Benchmark creators must be held out from fitting and calibration"
            )
        copies = challenges(held_out, donors, seed)
        auditor = self.calibration.predict(self.detectors.signals(copies))
        baseline = np.array([LargestJumpBaseline.score(h) for h in copies])
        if capture is not None:
            capture(self, auditor, baseline)

        def compare(kinds):
            idx, y = paired_indices(len(held_out), kinds)
            return Comparison(
                original_count=len(y) // 2,
                altered_count=len(y) // 2,
                campaign_auditor=metrics(y, auditor[idx], self.auditor_threshold),
                largest_jump_baseline=metrics(y, baseline[idx], self.baseline_threshold),
            )

        return compare(range(3)), {kind: compare([k]) for k, kind in enumerate(KINDS)}
