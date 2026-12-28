"""Five rolling origins. Score only after every forecast has been committed in memory."""

import random
from collections.abc import Sequence
from datetime import UTC, datetime
from math import log2
from statistics import fmean

from ml_engine.data.splits import WINDOW, DataLeakageError, Split

from .forecaster import WEEK, eligible, growth, weekly_counts
from .schemas import Evaluation, EvaluationDate, Metrics


def origins(end: datetime, window: Split, dates: Sequence[datetime] | None = None):
    if window not in (Split.TUNING, Split.FINAL_TEST):
        raise ValueError("Choose TUNING or FINAL_TEST")
    start = end - (2 if window == Split.TUNING else 1) * WINDOW
    if dates is None:
        dates = [start + i * WEEK for i in range(5)]
    if len(dates) != 5 or len(set(dates)) != 5 or any(d.utcoffset() is None for d in dates):
        raise ValueError("Provide five distinct timezone-aware origins")
    dates = sorted(d.astimezone(UTC) for d in dates)
    if dates[0] < start or dates[-1] + 4 * WEEK > start + WINDOW:
        raise DataLeakageError("Each 28-day target must be within the evaluation window")
    return dates


def rank(totals, previous):
    return sorted(
        totals, key=lambda i: (-growth(totals[i], previous[i]), previous[i] - totals[i], i)
    )


class LastMonthFastestGrowersBaseline:
    @staticmethod
    def predict(history):
        recent = {i: sum(y[-4:]) for i, y in history.items()}
        earlier = {i: sum(y[-8:-4]) for i, y in history.items()}
        totals = {i: recent[i] * (1 + growth(recent[i], earlier[i])) for i in recent}
        return rank(recent, earlier), totals


class RandomChoiceBaseline:
    @staticmethod
    def predict(previous, seed):
        # Random ranking carries no volume model. Use last-month persistence for errors.
        return random.Random(seed).sample(sorted(previous), k=10), previous


def score(ranking, totals, actual, relevant) -> Metrics:
    hits = [i in relevant for i in ranking[:10]]
    dcg = sum(hit / log2(k + 2) for k, hit in enumerate(hits))
    ideal = sum(1 / log2(k + 2) for k in range(len(relevant)))
    errors = {i: abs(totals[i] - value) for i, value in actual.items()}
    percentages = [100 * errors[i] / value for i, value in actual.items() if value]
    return Metrics(
        precision_at_10=sum(hits) / 10,
        recall_at_10=sum(hits) / len(relevant),
        ndcg_at_10=dcg / ideal,
        mae=fmean(errors.values()),
        mape_percent=fmean(percentages) if percentages else None,
    )


def average(scores: list[Metrics]) -> Metrics:
    means = {}
    for field in Metrics.model_fields:
        values = [getattr(s, field) for s in scores if getattr(s, field) is not None]
        means[field] = fmean(values) if values else None
    return Metrics(**means)


def predict_at(times, start, models, origin):
    weeks = (origin - start) // WEEK
    history = {}
    for i, dates in enumerate(times):
        y = weekly_counts(dates, origin, weeks)
        if eligible(y):
            history[i] = y
    if len(history) < 10:
        raise ValueError(f"Fewer than ten eligible topics at {origin.isoformat()}")
    previous = {i: sum(y[-4:]) for i, y in history.items()}
    predictions = {}
    for name in models[0]:
        totals = {i: models[i][name].predict(y, origin).total for i, y in history.items()}
        predictions[name] = rank(totals, previous), totals
    predictions["LastMonthFastestGrowersBaseline"] = LastMonthFastestGrowersBaseline.predict(
        history
    )
    return previous, predictions


def evaluate(times, predictions, window, provenance) -> Evaluation:
    results = []
    for origin, (previous, forecasts) in predictions.items():
        actual = {i: sum(weekly_counts(times[i], origin + 4 * WEEK, 4)) for i in previous}
        relevant = set(rank(actual, previous)[:10])
        scores = {
            name: score(order, totals, actual, relevant)
            for name, (order, totals) in forecasts.items()
        }
        scores["RandomChoiceBaseline"] = average(
            [
                score(*RandomChoiceBaseline.predict(previous, seed), actual, relevant)
                for seed in range(100)
            ]
        )
        results.append(
            EvaluationDate(
                origin=origin,
                eligible_topics=len(actual),
                nonzero_actuals=sum(v > 0 for v in actual.values()),
                scores=scores,
            )
        )
    return Evaluation(
        **provenance,
        window=window.value,
        dates=results,
        averages={name: average([r.scores[name] for r in results]) for name in results[0].scores},
    )
