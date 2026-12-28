"""History evidence on immutable chronological posts. No brief or benchmark labels here."""

from dataclasses import dataclass
from datetime import timedelta

import numpy as np
from scipy.spatial.distance import jensenshannon
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import LocalOutlierFactor

from ml_engine.data.splits import Record, SplitGuard, SplitRow

from .schemas import Flag, Integrity

DAY = timedelta(days=1)


@dataclass(frozen=True)
class Post:
    record: Record
    topic: int
    vector: np.ndarray

    @property
    def time(self):
        return self.record.published_at


History = tuple[Post, ...]


@dataclass(frozen=True)
class Signal:
    score: float
    evidence: str


@dataclass(frozen=True)
class Signals:
    spike: Signal
    gap: Signal
    drift: Signal

    def values(self):
        return [self.spike.score, self.gap.score, self.drift.score]

    def explain(self, risk: float) -> Integrity:
        status = "HIGH_RISK" if risk >= 0.7 else "CAUTION" if risk >= 0.25 else "TRUSTED"
        flags = []
        for code, signal in (
            ("ABNORMAL_SPIKE", self.spike),
            ("HISTORY_GAP", self.gap),
            ("RECENT_TOPIC_SHIFT", self.drift),
        ):
            if signal.score >= 0.5 or (risk >= 0.25 and signal.score == max(self.values())):
                flags.append(Flag(code=code, evidence=signal.evidence, score=signal.score))
        return Integrity(
            trust_risk_score=risk,
            trust_status=status,
            integrity_flags=flags,
            spike_score=self.spike.score,
            gap_score=self.gap.score,
            drift_score=self.drift.score,
        )


def continuity(history: History) -> Signal:
    gaps = np.array([(b.time - a.time) / DAY for a, b in zip(history, history[1:], strict=False)])
    i = int(gaps.argmax())
    q1, typical, q3 = np.percentile(gaps, [25, 50, 75])
    iqr = q3 - q1
    excess = max(0, gaps[i] - typical - 2 * iqr)
    share = gaps[i] / max(gaps.sum(), 1e-9)
    score = min(1, share / 0.3) * min(1, excess / max(3 * typical, 1e-9))
    return Signal(
        float(score),
        (
            f"No posts between {history[i].time.date()} and {history[i + 1].time.date()} "
            f"({gaps[i]:.1f} days, {share:.0%} of history). "
            f"The median interval was {typical:.1f} days with IQR {iqr:.1f} days."
        ),
    )


def cosine_distance(a, b):
    norm = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.clip(1 - (a @ b) / norm, 0, 2)) if norm else 0.0


def topic_drift(history: History) -> Signal:
    vectors = np.stack([p.vector for p in history])
    distance = cosine_distance(vectors[:-5].mean(axis=0), vectors[-5:].mean(axis=0))
    labels = [p.topic for p in history]
    size = max(labels) + 1
    prior = np.bincount(labels[:-5], minlength=size)
    recent = np.bincount(labels[-5:], minlength=size)
    js = float(jensenshannon(prior, recent, base=2) ** 2)
    score = 0.65 * min(1, distance / 0.75) + 0.35 * min(1, js)
    return Signal(
        score,
        (
            f"The last five captions differ from the preceding {len(history) - 5}. "
            f"Cosine distance was {distance:.2f} and topic Jensen-Shannon divergence was {js:.2f}."
        ),
    )


def residuals(history: History):
    """Robust trailing levels in log performance and log performance per follower."""
    times = np.array([p.time for p in history])
    ends = np.searchsorted(times, times, side="left")
    idx = np.flatnonzero(ends >= 5)
    if not len(idx):
        return idx, np.empty((0, 4))
    level = np.log1p([p.record.performance for p in history])
    followers = np.log1p([p.record.followers for p in history])
    values = np.column_stack([level, level - followers])
    offsets = ends[idx, None] - np.arange(1, 11)
    previous = values[offsets.clip(min=0)]
    previous[offsets < 0] = np.nan
    med = np.nanmedian(previous, axis=1)
    mad = np.nanmedian(np.abs(previous - med[:, None, :]), axis=1)
    delta = values[idx] - med
    z = delta / np.maximum(1.4826 * mad, 0.15)
    return idx, np.column_stack([delta, z])


def spike(history, idx, x, forest, lof):
    if not len(idx):
        return Signal(0, "Insufficient distinct earlier posts for a spike comparison.")
    # Magnitude gates the novelty measures so that unusually low outcomes are not spikes.
    magnitude = np.clip((x[:, :2].mean(axis=1) - np.log(1.6)) / np.log(5 / 1.6), 0, 1)
    robust = np.clip(x[:, 2:].mean(axis=1) / 6, 0, 1)
    isolation = np.clip((-forest - 0.42) / 0.25, 0, 1)
    local = np.clip((-lof - 1) / 1.5, 0, 1)
    strength = magnitude * (0.4 + 0.25 * robust + 0.2 * isolation + 0.15 * local)
    # Reward repeated high residuals within a contiguous fortnight.
    pair = np.zeros(len(idx))
    for i in range(1, len(idx)):
        if history[idx[i]].time - history[idx[i - 1]].time < 14 * DAY:
            pair[i] = min(strength[i], strength[i - 1])
    combined = 0.82 * strength + 0.18 * pair
    best = int(combined.argmax())
    repeated = " A second elevated post occurred within 14 days." if pair[best] >= 0.5 else ""
    return Signal(
        float(combined[best]),
        (
            f"On {history[idx[best]].time.date()}, performance was about {np.exp(x[best, 0]):.1f}x "
            f"its trailing level and {np.exp(x[best, 1]):.1f}x after follower normalization. "
            f"Robust z-score {x[best, 2]:.1f}, Isolation Forest anomaly strength "
            f"{isolation[best]:.2f}, local outlier factor {-lof[best]:.2f}.{repeated}"
        ),
    )


class Detectors:
    def fit(self, rows: tuple[SplitRow, ...], histories: list[History]):
        records = SplitGuard.training_rows(rows)
        if {p.record for h in histories for p in h} != set(records):
            raise ValueError("Reference histories must match the guarded training rows")
        x = np.vstack([residuals(h)[1] for h in histories])
        if len(x) < 3:
            raise ValueError("Insufficient reference observations")
        self.forest = IsolationForest(n_estimators=80, random_state=42, n_jobs=1).fit(x)
        self.lof = LocalOutlierFactor(n_neighbors=min(20, len(x) - 1), novelty=True).fit(x)
        return self

    def signals(self, histories: list[History]) -> list[Signals]:
        if any(len(h) < 6 for h in histories):
            raise ValueError("At least six posts required for a history comparison")
        batches = [residuals(h) for h in histories]
        matrix = np.vstack([x for _, x in batches])
        forest = self.forest.score_samples(matrix) if len(matrix) else []
        lof = self.lof.score_samples(matrix) if len(matrix) else []
        offset = 0
        result = []
        for h, (idx, x) in zip(histories, batches, strict=True):
            span = slice(offset, offset + len(x))
            jump = spike(h, idx, x, forest[span], lof[span])
            result.append(Signals(jump, continuity(h), topic_drift(h)))
            offset += len(x)
        return result


class RiskCalibration:
    """Monotone Platt calibration of the strongest irregularity signal."""

    def fit(self, signals, labels):
        x = [[max(s.values())] for s in signals]
        self.regression = LogisticRegression(C=10, random_state=42).fit(x, labels)
        if self.regression.coef_[0, 0] <= 0:
            raise ValueError("Calibration did not learn an increasing risk curve")
        return self

    def predict(self, signals):
        return self.regression.predict_proba([[max(s.values())] for s in signals])[:, 1]
