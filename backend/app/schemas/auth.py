from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from backend.app.models import Role


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class EmailInput(StrictBody):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def canonical_email(cls, email: str) -> str:
        return email.lower()


class NewAccount(EmailInput):
    password: SecretStr = Field(min_length=12, max_length=128)


class Registration(NewAccount):
    role: Literal["BRAND", "INFLUENCER"]


Code = Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


DEMO_AGENCY_ALIAS = "agency.demo@spenditright.local"
DEMO_AGENCY_EMAIL = "agency.demo@spenditright.example"


class Login(EmailInput):
    email: EmailStr | Literal[DEMO_AGENCY_ALIAS]
    password: SecretStr = Field(min_length=1, max_length=128)
    totp_code: Code | None = None


class Setup(StrictBody):
    password: SecretStr = Field(min_length=1, max_length=128)


class Verification(StrictBody):
    code: Code


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: Role
    is_active: bool
    is_email_verified: bool
    totp_enabled: bool
    timezone: str
    language: str
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    expires_in: int
    token_type: Literal["bearer"] = "bearer"


class SessionView(BaseModel):
    id: UUID
    login_ip: str | None
    user_agent: str | None
    created_at: datetime
    expires_at: datetime
    current: bool


class Patch(StrictBody):
    @model_validator(mode="after")
    def nonempty(self):
        if not self.model_fields_set or any(
            getattr(self, name) is None for name in self.model_fields_set
        ):
            raise ValueError("Provide at least one non-null change")
        return self


Language = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")]
Label = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$"),
]


class SettingsPatch(Patch):
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    language: Language | None = None

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        if value is None:
            raise ValueError("Missing time zone")
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Unknown time zone") from exc
        return value


class BrandPatch(Patch):
    company: Label | None = None
    industry: Label | None = None
    website: HttpUrl | None = None

    @field_validator("website")
    @classmethod
    def safe_website(cls, value: HttpUrl) -> HttpUrl:
        if not value or value.username or value.password or len(str(value)) > 2048:
            raise ValueError("Provide an HTTP(S) website without credentials")
        return value


Rate = Annotated[float, Field(ge=0, le=1_000_000_000, allow_inf_nan=False)]


class CreatorPatch(Patch):
    display_name: Label | None = None
    bio: str | None = Field(default=None, max_length=600)
    photo_url: HttpUrl | None = None
    audience_fit: Label | None = None
    availability: Label | None = None
    publish_rate: bool | None = None
    post_rate_inr: int | None = Field(default=None, gt=0, le=1_000_000_000)

    @field_validator("photo_url")
    @classmethod
    def safe_photo(cls, value: HttpUrl) -> HttpUrl:
        if not value or value.scheme != "https" or value.username or value.password:
            raise ValueError("Public HTTPS image required")
        return value

    niche: Label | None = None
    location: Label | None = None
    languages: list[Language] | None = Field(default=None, max_length=50)
    custom_rates: dict[Label, Rate] | None = Field(default=None, max_length=50)
    visibility: Literal["PUBLIC", "PRIVATE"] | None = None


class AgencyPatch(Patch):
    services: list[Label] | None = Field(default=None, max_length=50)
    commission_default: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)

    @field_validator("commission_default")
    @classmethod
    def percent_precision(cls, value: float) -> float:
        if value is None or round(value, 2) != value:
            raise ValueError("Use at most two decimal places")
        return value


Onboarding = BrandPatch | CreatorPatch | AgencyPatch
