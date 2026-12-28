"""Request contracts for human review and campaign collaboration."""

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
    StrictFloat,
    StrictInt,
    model_validator,
)

from backend.app.models.trustgate import CheckStatus, CheckType, DocumentType


class Body(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True, allow_inf_nan=False
    )


Name = Annotated[str, Field(min_length=1, max_length=150)]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
Claim = Annotated[str, Field(min_length=1, max_length=500)]
Money = Annotated[Decimal, Field(gt=0, max_digits=13, decimal_places=2)]


FileContent = Annotated[str, Field(min_length=4, max_length=2_796_204)]


class Document(Body):
    doc_type: DocumentType
    content_base64: FileContent


class InformationRequest(Body):
    check_type: CheckType
    message: Text


class Supplement(Body):
    request_id: UUID
    message: Text
    evidence_documents: list[Document] = Field(default_factory=list, max_length=8)


class Submission(Body):
    brand_id: UUID | None = None
    campaign_id: Name | None = None
    name: Name
    category: Name
    description: Text
    manufacturer: Name | None = None
    seller_info: Text | None = None
    website_url: HttpUrl | None = None
    purchase_url: HttpUrl | None = None
    specifications_json: dict[Name, Claim | StrictInt | StrictFloat | StrictBool] = Field(
        default_factory=dict, max_length=100
    )
    advertised_claims_json: list[Claim] = Field(default_factory=list, max_length=50)
    sample_available: StrictBool = False
    product_photos: list[FileContent] = Field(default_factory=list, max_length=4)
    image_url: HttpUrl | None = None
    compensation: Claim | None = None
    deliverables: Text | None = None
    eligibility: Text | None = None
    application_deadline: AwareDatetime | None = None
    evidence_documents: list[Document] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def unique_claims(self):
        if self.image_url and (
            self.image_url.scheme != "https" or self.image_url.username or self.image_url.password
        ):
            raise ValueError("Public HTTPS image required")
        if len(set(self.advertised_claims_json)) != len(self.advertised_claims_json):
            raise ValueError("Duplicate claims")
        return self


class ReviewCheck(Body):
    status: CheckStatus
    reviewer_notes: Text
    evidence_refs_json: list[UUID] = Field(default_factory=list, max_length=8)
    verified_claims: list[Claim] = Field(default_factory=list, max_length=50)


class Decision(Body):
    decision: Literal["VERIFIED_WITH_LIMITATIONS", "REJECTED"]
    reviewer_notes: Text
    review_due_at: AwareDatetime | None = None


class EngagementTerms(Body):
    brand_id: UUID
    campaign_id: Name
    commission_rate_pct: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    negotiation_notes: Text | None = None


class ChangeEngagement(Body):
    status: Literal["ACTIVE", "CLOSED"]


class Commission(Body):
    reference: Name
    eligible_amount_inr: Money


class Note(Body):
    description: Text


class Dispatch(Body):
    status: Literal["APPROVED", "SHIPPED"]
    tracking_number: Name | None = None
    testing_instructions: Text | None = None

    @model_validator(mode="after")
    def tracking(self):
        if (self.status == "SHIPPED") != (self.tracking_number is not None):
            raise ValueError("Provide tracking only when shipping")
        return self


class TruthReview(Body):
    sample_shipment_id: UUID
    matches_specs: StrictBool
    works_as_claimed: StrictBool
    strengths: Text
    weaknesses: Text
    would_recommend: StrictBool
    supporting_evidence_urls: list[HttpUrl] = Field(default_factory=list, max_length=10)
    evidence_files: list[FileContent] = Field(default_factory=list, max_length=4)
    is_paid_promotion: StrictBool = False

    @model_validator(mode="after")
    def unpaid(self):
        if self.is_paid_promotion:
            raise ValueError("Paid promotions cannot be truth reviews")
        return self
