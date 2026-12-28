"""Public, source-labelled reports. No machine learning imports in the web process."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeFloat, model_validator

from ml_engine.data.splits import Source


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Meta(Contract):
    data_source_type: Source
    dataset_id: str
    as_of: AwareDatetime
    metric: Literal["performance", "views", "likes"]
    model: Literal["CatBoost-CQR"] = "CatBoost-CQR"
    target_coverage: float = 0.80


class Metrics(Contract):
    count: int = Field(gt=0)
    coverage: float = Field(ge=0, le=1)
    mae: NonNegativeFloat
    rmse: NonNegativeFloat
    mean_interval_width: NonNegativeFloat
    pinball_loss: dict[str, NonNegativeFloat]


class Scores(Metrics):
    in_coverage_band: bool
    per_tier: dict[str, Metrics]


class Calibration(Contract):
    q_hat: float
    tuning: Scores
    final_test: Scores


class Evaluation(Meta):
    train_count: int
    topic_embedding: str
    history_only: Calibration
    with_draft: Calibration


class Driver(Contract):
    feature: str
    contribution: float


class Forecast(Contract):
    creator_id: str
    usual_result: NonNegativeFloat
    pred_low: NonNegativeFloat
    pred_median: NonNegativeFloat
    pred_high: NonNegativeFloat
    width_ratio: NonNegativeFloat
    growth_slope_4w: float
    consistency: Literal["CONSISTENT", "GROWING", "VOLATILE"]
    drivers: list[Driver] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def ordered(self):
        if not self.pred_low <= self.pred_median <= self.pred_high:
            raise ValueError("Crossed prediction interval")
        return self


class CreatorForecast(Meta, Forecast):
    context: Literal["history_only"] = "history_only"
    driver_units: Literal["median_log_ratio"] = "median_log_ratio"
    usual_views: NonNegativeFloat | None


class Snapshot(Contract):
    evaluation: Evaluation
    forecasts: dict[str, Forecast]

    @model_validator(mode="after")
    def consistent(self):
        demo = self.evaluation.data_source_type == "DEMO_SEED"
        if not self.forecasts or any(
            key != forecast.creator_id or key.casefold().startswith("demo_seed:") != demo
            for key, forecast in self.forecasts.items()
        ):
            raise ValueError("Inconsistent creator source or ID")
        return self
