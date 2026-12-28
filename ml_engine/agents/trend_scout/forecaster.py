"""Rolling weekly counts with TRAIN-only parameter estimation."""

from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import NormalDist
from typing import Protocol

import numpy as np
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import Holt

from ml_engine.data.splits import SplitGuard, SplitRow

from .topics import FrozenTopics

WEEK = timedelta(days=7)
Z80 = NormalDist().inv_cdf(0.90)


def weekly_counts(times: list[datetime], origin: datetime, weeks: int) -> list[int]:
    """Input timestamps are sorted. Each bin includes its left edge only."""
    edges = [bisect_left(times, origin - i * WEEK) for i in range(weeks, -1, -1)]
    return [b - a for a, b in zip(edges, edges[1:], strict=False)]


def eligible(history: list[int]) -> bool:
    return sum(history[-8:]) >= 10


def growth(total: float, previous: int) -> float:
    return (total - previous) / max(previous, 1)


@dataclass(frozen=True)
class Forecast:
    forecast: list[float]
    lower: list[float]
    upper: list[float]

    @property
    def total(self):
        return sum(self.forecast)


def _interval(mean, variance) -> Forecast:
    center = np.maximum(0, mean)
    width = Z80 * np.sqrt(variance)
    return Forecast(
        center.tolist(), np.maximum(0, center - width).tolist(), (center + width).tolist()
    )


class Forecaster(Protocol):
    def predict(self, history: list[int], origin: datetime) -> Forecast: ...


class DampedHolt:
    def __init__(self, y):
        result = Holt(y, damped_trend=True, initialization_method="estimated").fit()
        self.params = result.params
        self.variance = float(np.mean(result.resid**2))

    def predict(self, history, origin):
        # Replay observed weeks with the fitted coefficients, without optimizing again.
        p = self.params
        level, trend = p["initial_level"], p["initial_trend"]
        alpha, beta, phi = p["smoothing_level"], p["smoothing_trend"], p["damping_trend"]
        for count in history:
            error = count - (level + phi * trend)
            level = level + phi * trend + alpha * error
            trend = phi * trend + alpha * beta * error
        steps = np.cumsum(phi ** np.arange(1, 5))
        # Additive innovation weights for the damped Holt recursion.
        weights = alpha * (1 + beta * steps[:-1])
        return _interval(level + trend * steps, self.variance * np.r_[1, 1 + np.cumsum(weights**2)])


class Autoregression:
    """Stationary ARIMA(1,0,0). Its last observation suffices for conditional forecasts."""

    def __init__(self, y):
        if np.ptp(y) == 0:
            self.mean, self.phi, self.variance = y[0], 0.0, 0.0
        else:
            fit = ARIMA(y, order=(1, 0, 0)).fit()
            self.mean, self.phi, self.variance = fit.params

    def predict(self, history, origin):
        mean = self.mean + self.phi ** np.arange(1, 5) * (history[-1] - self.mean)
        return _interval(mean, self.variance * np.cumsum(self.phi ** (2 * np.arange(4))))


class MovingAverage:
    def __init__(self, y):
        self.variance = np.mean([(y[i] - y[i - 8 : i].mean()) ** 2 for i in range(8, len(y))])

    def predict(self, history, origin):
        return _interval(np.full(4, np.mean(history[-8:])), self.variance)


class ProphetAdapter:
    """Optional direct calendar forecast. The trend is never refitted on a holdout."""

    def __init__(self, y, cutoff):
        try:
            import pandas as pd
            from prophet import Prophet
        except ImportError as exc:
            raise RuntimeError("Install prophet to enable --prophet") from exc
        dates = [cutoff.replace(tzinfo=None) - i * WEEK for i in range(len(y), 0, -1)]
        self.model = Prophet(uncertainty_samples=0).fit(pd.DataFrame({"ds": dates, "y": y}))
        residuals = y - self.model.predict(pd.DataFrame({"ds": dates})).yhat.to_numpy()
        self.variance = np.mean(residuals**2)

    def predict(self, history, origin):
        import pandas as pd

        dates = [origin.replace(tzinfo=None) + i * WEEK for i in range(4)]
        mean = self.model.predict(pd.DataFrame({"ds": dates})).yhat.to_numpy()
        return _interval(mean, self.variance)


def fit_forecasters(
    rows: tuple[SplitRow, ...], topics: FrozenTopics, *, prophet: bool = False
) -> dict[int, dict[str, Forecaster]]:
    records = SplitGuard.training_rows(rows)
    cutoff = topics.train_until
    weeks = (cutoff - min(r.published_at for r in records)) // WEEK
    if weeks < 9:
        raise ValueError("Need at least nine complete TRAIN weeks")
    times = [[] for _ in topics.labels]
    for r, i in zip(records, topics.transform(rows), strict=True):
        times[i].append(r.published_at)
    models = {}
    for i, dates in enumerate(times):
        y = np.array(weekly_counts(sorted(dates), cutoff, weeks), dtype=float)
        models[i] = {"ETS": DampedHolt(y), "ARIMA": Autoregression(y), "MA8": MovingAverage(y)}
        if prophet:
            models[i]["Prophet"] = ProphetAdapter(y, cutoff)
    return models
