"""Train-only CatBoost quantiles with a separate finite-sample CQR step."""

from dataclasses import dataclass, replace
from datetime import datetime
from math import ceil, log1p

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor, Pool

from ml_engine.data.splits import DataLeakageError, Source, Split, SplitGuard

from .features import Batch

QUANTILES = (0.10, 0.50, 0.90)
COVERAGE = 0.80


def adjustment(y, bounds) -> float:
    """Exact order statistic, including the finite-sample correction."""
    n = len(y)
    k = ceil((n + 1) * COVERAGE)
    if k > n:
        raise ValueError("Too few TUNING rows for finite-sample calibration")
    scores = np.maximum(bounds[:, 0] - y, y - bounds[:, 2])
    return float(np.partition(scores, k - 1)[k - 1])


def consistency(width_ratio, slope):
    if width_ratio > 1:
        return "VOLATILE"
    if slope > log1p(0.05):
        return "GROWING"
    return "CONSISTENT"


@dataclass(frozen=True)
class QuantileModel:
    regressors: tuple[CatBoostRegressor, ...]
    with_draft: bool
    source: Source
    end: datetime
    q_hat: float | None = None

    @classmethod
    def fit(cls, train: Batch, *, with_draft: bool):
        records = SplitGuard.training_rows(train.rows)
        x = train.inputs(with_draft)
        pool = Pool(x, train.targets, cat_features=["topic_id"] if with_draft else [])
        models = []
        for q in QUANTILES:
            model = CatBoostRegressor(
                loss_function=f"Quantile:alpha={q}",
                iterations=180,
                depth=6,
                learning_rate=0.07,
                random_seed=42,
                thread_count=2,
                has_time=True,
                one_hot_max_size=128,
                allow_writing_files=False,
                verbose=False,
            )
            models.append(model.fit(pool))
        return cls(tuple(models), with_draft, records[0].data_source_type, train.rows[0].t_end)

    def check(self, batch: Batch, split: Split):
        if not batch.rows or any(
            row.split != split
            or row.t_end != self.end
            or row.record.data_source_type != self.source
            for row in batch.rows
        ):
            raise DataLeakageError(f"Expected only {split} from the original dataset")

    def _log_quantiles(self, frame: pd.DataFrame):
        if list(frame.columns) != self.regressors[1].feature_names_:
            raise ValueError("Unexpected feature schema")
        values = np.column_stack([m.predict(frame, thread_count=2) for m in self.regressors])
        # Resolve crossing without changing the median model or its SHAP explanation.
        values[:, 0] = np.minimum(values[:, 0], values[:, 1])
        values[:, 2] = np.maximum(values[:, 2], values[:, 1])
        return values

    def calibrate(self, tuning: Batch):
        self.check(tuning, Split.TUNING)
        if self.q_hat is not None:
            raise ValueError("Model is already calibrated")
        estimates = self._log_quantiles(tuning.inputs(self.with_draft))
        return replace(self, q_hat=adjustment(tuning.targets, estimates))

    def predict(self, frame: pd.DataFrame):
        if self.q_hat is None:
            raise ValueError("Calibration is required")
        y = self._log_quantiles(frame)
        y[:, 0] = np.minimum(y[:, 0] - self.q_hat, y[:, 1])
        y[:, 2] = np.maximum(y[:, 2] + self.q_hat, y[:, 1])
        usual = frame.usual_result.to_numpy()[:, None]
        return np.maximum(0, np.exp(y) * (usual + 1) - 1)

    def drivers(self, frame: pd.DataFrame):
        """Signed local contributions to the median log ratio. Omit the intercept."""
        pool = Pool(frame, cat_features=["topic_id"] if self.with_draft else [])
        values = self.regressors[1].get_feature_importance(pool, type="ShapValues", thread_count=2)
        return [
            [
                {"feature": frame.columns[i], "contribution": float(row[i])}
                for i in np.argsort(-np.abs(row[:-1]), kind="stable")[:5]
            ]
            for row in values
        ]
