"""Shared JSON contract. The API never imports the training stack."""

from math import isclose
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    model_validator,
)

from ml_engine.data.splits import Source

FourWeeks = Annotated[list[NonNegativeFloat], Field(min_length=4, max_length=4)]
Score = Annotated[float, Field(ge=0, le=1)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Provenance(StrictModel):
    data_source_type: Source
    dataset_id: str
    embedding: str
    train_until: AwareDatetime
    train_count: int
    topic_count: int = Field(ge=50)


class Metrics(StrictModel):
    precision_at_10: Score
    recall_at_10: Score
    ndcg_at_10: Score
    mae: NonNegativeFloat
    mape_percent: NonNegativeFloat | None


class EvaluationDate(StrictModel):
    origin: AwareDatetime
    eligible_topics: int = Field(ge=10)
    nonzero_actuals: NonNegativeInt
    scores: dict[str, Metrics]


class Evaluation(Provenance):
    window: Literal["TUNING", "FINAL_TEST"]
    random_seeds: Literal[100] = 100
    dates: list[EvaluationDate] = Field(min_length=5, max_length=5)
    averages: dict[str, Metrics]


class Topic(StrictModel):
    topic_id: NonNegativeInt
    label: str
    eligible: bool
    history: list[NonNegativeInt]
    forecast: FourWeeks
    lower: FourWeeks
    upper: FourWeeks
    growth_delta: float
    growth_rate: float

    @model_validator(mode="after")
    def validate_forecast(self):
        if self.eligible != (sum(self.history[-8:]) >= 10):
            raise ValueError("Eligibility disagrees with the last eight weeks")
        if any(
            not lo <= point <= hi
            for lo, point, hi in zip(self.lower, self.forecast, self.upper, strict=True)
        ):
            raise ValueError("Invalid weekly forecast interval")
        prior = sum(self.history[-4:])
        delta = sum(self.forecast) - prior
        if not isclose(self.growth_delta, delta, abs_tol=1e-8) or not isclose(
            self.growth_rate, delta / max(1, prior), abs_tol=1e-8
        ):
            raise ValueError("Growth disagrees with the four-week totals")
        return self


class RelatedCreator(StrictModel):
    creator_id: str
    creator_name: str
    posts: int = Field(gt=0)


class TopicDetail(Topic):
    related_creators: list[RelatedCreator]
    related_brands: list[str]
    brand_data_available: bool
    related_products: list[str] = Field(default_factory=list)


class Metadata(Provenance):
    origin: AwareDatetime
    model: Literal["ARIMA(1,0,0)"]
    interval_level: float = Field(default=0.8, ge=0.8, le=0.8)
    cadence_days: Literal[7] = 7


class Top(Metadata):
    topics: list[Topic] = Field(max_length=10)


class Detail(Metadata):
    topic: TopicDetail


class Snapshot(StrictModel):
    metadata: Metadata
    topics: list[TopicDetail]
    evaluation: Evaluation

    @model_validator(mode="after")
    def consistent(self):
        if any(
            getattr(self.metadata, key) != getattr(self.evaluation, key)
            for key in Provenance.model_fields
        ):
            raise ValueError("Forecast and evaluation provenance differ")
        if sorted(t.topic_id for t in self.topics) != list(range(self.metadata.topic_count)):
            raise ValueError("Incomplete topic catalog")
        return self
