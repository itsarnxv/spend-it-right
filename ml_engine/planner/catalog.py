"""Validated offline inputs, shared by the optimizer and the API."""

from typing import Literal

from pydantic import AwareDatetime, Field, StrictInt, model_validator

from ml_engine.agents.campaign_auditor.schemas import Contract, Metadata
from ml_engine.data.splits import WINDOW

from .optimizer import Weights


class Trial(Contract):
    weights: Weights
    mean_roi: float
    mean_relative_regret: float = Field(ge=0)


class Validation(Metadata):
    split: Literal["TUNING"]
    origin: AwareDatetime
    end_exclusive: AwareDatetime
    outcome_count: int = Field(gt=0)
    budgets: list[int] = Field(min_length=1)
    trials: list[Trial] = Field(min_length=2)
    winner: Trial

    @model_validator(mode="after")
    def validated(self):
        if self.end_exclusive != self.as_of - WINDOW or not (
            self.as_of - 2 * WINDOW < self.origin < self.end_exclusive
        ):
            raise ValueError("Invalid tuning window")
        if self.winner != min(self.trials, key=lambda t: (t.mean_relative_regret, -t.mean_roi)):
            raise ValueError("Unvalidated weights")
        return self


class Identity(Contract):
    followers: int = Field(ge=0)
    topic_id: int = Field(ge=0)


class Catalog(Contract):
    validation: Validation
    embedding: str
    creators: dict[str, Identity]


class RateCards(Contract):
    dataset_id: str
    data_source_type: Literal["BENCHMARK_CSV", "DEMO_SEED"]
    custom_rates: dict[str, dict[str, StrictInt]]
