"""Contracts shared by offline scoring and the read-only API."""

from typing import Annotated, Literal

from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from ml_engine.data.splits import Source

Score = Annotated[float, Field(ge=0, le=1)]
Phrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
CreatorID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Phrases = Annotated[list[Phrase], Field(min_length=1, max_length=20)]
FlagName = Literal[
    "ABNORMAL_SPIKE", "HISTORY_GAP", "RECENT_TOPIC_SHIFT", "BRIEF_MISMATCH", "AVOID_LIST_CONFLICT"
]
Alteration = Literal["SPIKE_5X_2WK", "DELETE_ONE_THIRD", "TOPIC_SWAP_LAST_5"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Brief(Contract):
    target_topics: Phrases
    target_audience: Phrase | Phrases = Field(
        validation_alias=AliasChoices("target_audience", "audience")
    )
    things_to_avoid: list[Phrase] = Field(default_factory=list, max_length=30)

    @field_validator("target_topics", "target_audience", "things_to_avoid")
    @classmethod
    def real_words(cls, value):
        phrases = [value] if isinstance(value, str) else value
        if any(not any(c.isalnum() for c in p) for p in phrases):
            raise ValueError("Each phrase needs a word or number")
        return value


class AuditRequest(Contract):
    creator_ids: list[CreatorID] = Field(min_length=1, max_length=50)
    brief: Brief

    @field_validator("creator_ids")
    @classmethod
    def unique(cls, ids):
        if len(set(ids)) != len(ids):
            raise ValueError("Repeated creator")
        return ids


class Flag(Contract):
    code: FlagName
    evidence: str
    score: Score


class Integrity(Contract):
    trust_risk_score: Score
    trust_status: Literal["TRUSTED", "CAUTION", "HIGH_RISK"]
    integrity_flags: list[Flag]
    spike_score: Score
    gap_score: Score
    drift_score: Score


class Profile(Contract):
    integrity: Integrity
    vector: dict[str, float]
    captions: list[str]


class Candidate(Integrity):
    creator_id: str
    brief_fit_score: Score
    topic_similarity: Score
    audience_similarity: Score
    hard_violation_score: Score


class Metadata(Contract):
    dataset_id: str
    data_source_type: Source
    as_of: AwareDatetime


class AuditResponse(Metadata):
    candidates: list[Candidate]
    interpretation: str = (
        "Trust Risk summarizes irregular history signals. Review the evidence with the creator. "
        "Audience fit uses caption language only."
    )


class Metrics(Contract):
    precision: Score
    recall: Score
    f1: Score
    roc_auc: Score


class Comparison(Contract):
    original_count: int
    altered_count: int
    campaign_auditor: Metrics
    largest_jump_baseline: Metrics


class Evaluation(Metadata):
    seed: int
    embedding: str
    reference_creators: int
    calibration_creators: int
    held_out_creators: int
    baseline_threshold: float
    auditor_threshold: float
    overall: Comparison
    per_alteration: dict[Alteration, Comparison]
    protocol: str = "Paired original and synthetically altered histories, balanced per alteration"


class Snapshot(Contract):
    evaluation: Evaluation
    idf: dict[str, float]
    profiles: dict[str, Profile]

    @model_validator(mode="after")
    def check_source(self):
        demo = self.evaluation.data_source_type == "DEMO_SEED"
        if not self.profiles or any(
            key.casefold().startswith("demo_seed:") != demo for key in self.profiles
        ):
            raise ValueError("Creator source mismatch")
        return self
