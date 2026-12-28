"""Read-only scoring of calibrated predictions in the original performance units."""

import numpy as np

from ml_engine.data.splits import DataLeakageError, Split

from .features import Batch, tier
from .model import QUANTILES, QuantileModel
from .schemas import Metrics, Scores


def metrics(actual: np.ndarray, forecasts: np.ndarray) -> Metrics:
    low, center, high = forecasts.T
    if not np.all((0 <= low) & (low <= center) & (center <= high)):
        raise ValueError("Invalid quantile ordering")
    losses = {}
    for q, prediction in zip(QUANTILES, forecasts.T, strict=True):
        residual = actual - prediction
        losses[f"q{int(100 * q)}"] = np.maximum(q * residual, (q - 1) * residual).mean()
    return Metrics(
        count=len(actual),
        coverage=((low <= actual) & (actual <= high)).mean(),
        mae=np.abs(actual - center).mean(),
        rmse=np.sqrt(np.mean((actual - center) ** 2)),
        mean_interval_width=(high - low).mean(),
        pinball_loss=losses,
    )


def evaluate(model: QuantileModel, batch: Batch, split: Split) -> Scores:
    if split not in (Split.TUNING, Split.FINAL_TEST):
        raise DataLeakageError("Only holdouts can be evaluated")
    model.check(batch, split)
    forecasts = model.predict(batch.inputs(model.with_draft))
    actual = batch.results
    tiers = np.array([tier(row.record.followers) for row in batch.rows])
    overall = metrics(actual, forecasts)
    return Scores(
        **overall.model_dump(),
        in_coverage_band=0.75 < overall.coverage < 0.85,
        per_tier={
            name: metrics(actual[tiers == name], forecasts[tiers == name])
            for name in sorted(set(tiers.tolist()))
        },
    )
