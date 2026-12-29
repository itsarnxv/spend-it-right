from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StrictBool,
    StrictInt,
    model_validator,
)

from backend.app.models import Platform
from ml_engine.planner.optimizer import Weights
from ml_engine.planner.pricing import PricingMode

Text = Annotated[str, Field(min_length=1, max_length=150)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Draft(Body):
    product_id: UUID
    agency_id: UUID | None = None
    name: Text
    objective: Literal["MAXIMIZE_PERFORMANCE", "BRIEF_ALIGNED"] = "MAXIMIZE_PERFORMANCE"
    brief: str = Field(min_length=1, max_length=4000)
    target_audience_json: dict[Text, Text | list[Text]]
    topics_json: list[Text] = Field(min_length=1, max_length=30)
    things_to_avoid_json: list[Text] = Field(default_factory=list, max_length=50)
    budget_inr: StrictInt = Field(gt=0, le=10**12)
    target_creators: StrictInt = Field(default=4, ge=4, le=500)
    pricing_mode: PricingMode = PricingMode.COMPETITION_RATE_CARD
    platforms_json: list[Platform] = Field(min_length=1, max_length=5)
    target_locations_json: list[Text] = Field(default_factory=list, max_length=50)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def interval(self):
        if self.start_date > self.end_date:
            raise ValueError("Reversed campaign dates")
        return self


class Preview(Body):
    budgets: list[Annotated[StrictInt, Field(gt=0, le=10**12)]] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.budgets)) != len(self.budgets):
            raise ValueError("Choose different budgets")
        return self


class ReviewedBudget(Body):
    budget: StrictInt = Field(gt=0, le=10**12)
    revision: str = Field(pattern="^[0-9a-f]{64}$")


class Signal(Body):
    account_id: UUID
    topic: Text
    topic_growth: float
    trust_risk: float = Field(ge=0, le=1)
    fit: float = Field(ge=0, le=1)
    flags: list[Text]
    avoid_conflict: StrictBool
    critical: StrictBool


class LivePool(Body):
    campaign_id: UUID
    data_source_type: Literal["OAUTH_VERIFIED"]
    as_of: AwareDatetime
    split: Literal["TUNING"]
    weights: Weights
    signals: list[Signal] = Field(min_length=4, max_length=500)


class Publish(Body):
    post_id: UUID
    published_post_url: HttpUrl


class Disclosure(Body):
    ad_disclosure_verified: StrictBool


class ConversionUTM(Body):
    utm_source: Literal["spend_it_right"]
    utm_medium: Literal["creator"]
    utm_campaign: UUID
    utm_content: Text


class Conversion(Body):
    utm: ConversionUTM | None = None
    event_id: Text
    event_type: Literal["SITE_VISIT", "PURCHASE"]
    short_code: Text | None = None
    promo_code: Text | None = None
    revenue_inr: Decimal = Field(default=Decimal(0), ge=0, max_digits=16, decimal_places=2)
    occurred_at: AwareDatetime

    @model_validator(mode="after")
    def valid_event(self):
        if bool(self.short_code) == bool(self.promo_code):
            raise ValueError("Supply a single attribution key")
        if self.event_type == "SITE_VISIT" and self.revenue_inr:
            raise ValueError("Only purchases may carry revenue")
        if self.event_type == "PURCHASE" and "revenue_inr" not in self.model_fields_set:
            raise ValueError("Supply purchase revenue")
        return self


class Month(Body):
    month: str
    posts: int
    median_views: float | None
    view_growth: float | None
    dominant_topic: str | None
    topic_shift: bool | None
    format_counts: dict[str, int]
    irregular_spikes: int | None
    due: int
    on_time: int
    disclosures_verified: int


class TimeMachine(Body):
    creator_id: UUID
    months: list[Month]
    span_days: int
    full_year: bool


class Pair(Body):
    creators: tuple[UUID, UUID]
    shared_topics: list[str]
    complementary_topics: list[str]
    different_niches: bool
    demographic_overlap_proxy: float = Field(ge=0, le=1)


class Collaborations(Body):
    pairs: list[Pair]
    basis: str


class Placement(Body):
    creator_id: UUID
    deliverable_id: UUID
    previous_count: int
    prior_median_views: float
    views: int
    change: float
    diminishing_returns: bool


class Fatigue(Body):
    window_days: Literal[60]
    placements: list[Placement]
    basis: str


class Regret(Body):
    status: Literal["OBSERVED_REPLAY", "ZERO_DENOMINATOR", "INSUFFICIENT_HISTORY"]
    missing_creators: list[UUID] = Field(default_factory=list)
    optimal_posts: dict[str, int] | None = None
    chosen_performance: int | None = None
    optimal_performance: int | None = None
    regret_score: float | None = Field(default=None, ge=0, le=1)
    basis: str


class Direct(Body):
    attribution_type: Literal["TRACKED_DIRECT"] = "TRACKED_DIRECT"
    clicks: int
    site_visits: int
    purchases: int
    revenue_inr: Decimal
    cpa_inr: Decimal | None
    roas: Decimal | None


class Estimated(Body):
    attribution_type: Literal["MODEL_ESTIMATED"] = "MODEL_ESTIMATED"
    purchases: int
    revenue_inr: Decimal


class PostComparison(Body):
    slot: int
    views: int
    measured_low: float
    measured_prediction: float
    measured_high: float


class Performance(Body):
    post_comparisons: list[PostComparison] = Field(default_factory=list)
    allocated_inr: int
    verified_posts: int
    purchased_posts: int
    views: int | None
    engagement: int | None
    predicted_views: float
    measured_prediction: float | None
    measured_low: float | None = None
    measured_high: float | None = None
    error_views: float | None
    absolute_percentage_error: float | None
    tracked_direct: Direct
    model_estimated: Estimated | None


class Alert(Body):
    kind: Literal["MISSED_DEADLINE", "DISCLOSURE_REVIEW", "UNDERPERFORMING", "VOLUME_ANOMALY"]
    deliverable_id: UUID
    due_date: date
    actual_views: int | None
    expected_views: float
    suggestion: str


class Report(Body):
    campaign_id: UUID
    budget_utilization: float
    total: Performance
    by_creator: dict[str, Performance]
    by_platform: dict[str, Performance]
    alerts: list[Alert]


class CreatorEvidence(Body):
    creator_id: UUID
    views: int | None
    expected: float | None
    delta: float | None


class TopicMomentum(Body):
    creator_id: UUID
    topic: Text
    forecast_growth: float


class Autopsy(Body):
    result: Literal["ABOVE", "BELOW", "ON_TARGET", "INCOMPLETE"]
    creator_evidence: list[CreatorEvidence]
    topic_momentum: list[TopicMomentum]
    funnel: Direct
    model_estimated: Estimated | None
    findings: list[str]


class Scenario(Body):
    excluded_creator: UUID
    alternative_posts: dict[str, int]
    spend_inr: int
    reserve_inr: int
    chosen_expected: float
    alternative_expected: float
    chosen_observed: int | None
    alternative_observed_proxy: int | None
    basis: str
