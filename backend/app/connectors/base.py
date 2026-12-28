"""OAuth transport confines credentials to the adapter and returns allowlisted observations."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit

import httpx
from pydantic import AwareDatetime, BaseModel, Field, NonNegativeInt, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.app.models import Platform


class SocialSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    social_callback_base: str = "http://127.0.0.1:8000/api/v1/social"
    social_return_url: str = "http://127.0.0.1:5173/connect-accounts"
    meta_graph_version: str = Field(default="v27.0", pattern=r"^v[0-9]+\.[0-9]+$")
    enable_instagram_oauth: bool = False
    instagram_client_id: str = ""
    instagram_client_secret: SecretStr = SecretStr("")
    enable_youtube_oauth: bool = False
    youtube_client_id: str = ""
    youtube_client_secret: SecretStr = SecretStr("")
    enable_tiktok_oauth: bool = False
    tiktok_client_id: str = ""
    tiktok_client_secret: SecretStr = SecretStr("")
    enable_facebook_oauth: bool = False
    facebook_client_id: str = ""
    facebook_client_secret: SecretStr = SecretStr("")
    enable_linkedin_oauth: bool = False
    linkedin_client_id: str = ""
    linkedin_client_secret: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def secure_callback(self):
        for address in (self.social_callback_base, self.social_return_url):
            self.check_address(address)
        return self

    @staticmethod
    def check_address(address):
        url = urlsplit(address)
        if (
            not url.hostname
            or url.username
            or url.query
            or url.fragment
            or (
                url.scheme != "https"
                and not (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"})
            )
        ):
            raise ValueError("Register a fixed HTTPS callback base")


class RedactOAuth(logging.Filter):
    def filter(self, record):
        # Instagram's long-lived exchange requires query credentials. Uvicorn logs callback URLs.
        if (
            record.name == "uvicorn.access"
            and isinstance(record.args, tuple)
            and len(record.args) == 5
        ):
            ip, method, path, version, status = record.args
            if "?" in path:
                record.args = (ip, method, path.split("?")[0], version, status)
            return True
        text = record.getMessage()
        if ("/social/" in text and "/callback" in text) or any(
            key in text.lower()
            for key in (
                "access_token=",
                "client_secret=",
                "code_verifier=",
                "refresh_token=",
                "id_token=",
                "bearer ",
                "otpauth://",
            )
        ):
            record.msg = "OAuth request (sensitive URL omitted)"
            record.args = ()
        return True


for logger in ("httpx", "uvicorn.access", "httpcore.http11", "httpcore.http2"):
    logging.getLogger(logger).addFilter(RedactOAuth())


class ConnectorError(Exception):
    def __init__(self, status="FAILED", message="Provider request failed"):
        self.status = status
        super().__init__(message)


@dataclass(repr=False)
class Tokens:
    access: str
    refresh: str | None = None
    expires: datetime | None = None
    scopes: list[str] = field(default_factory=list)


class Profile(BaseModel):
    id: str = Field(min_length=1, max_length=255, pattern=r"^[a-zA-Z0-9_.:-]+$")
    name: str = Field(min_length=1, max_length=300)
    followers: NonNegativeInt | None = None
    uploads: str | None = None


class Media(BaseModel):
    id: str = Field(min_length=1, max_length=255)
    published_at: AwareDatetime
    caption: str | None = None
    media_format: str = Field(max_length=40)
    views: NonNegativeInt | None = None
    likes: NonNegativeInt | None = None
    comments: NonNegativeInt | None = None
    shares: NonNegativeInt | None = None


@dataclass
class Insights:
    media: list[Media] = field(default_factory=list)
    audience: list[dict] | None = None
    restriction: str | None = None


class BaseSocialConnector(ABC):
    platform: Platform
    auth_url: str
    token_url: str
    scopes: tuple[str, ...]
    capabilities: tuple[str, ...] = ("profile",)
    separator = " "
    client_key = "client_id"

    def __init__(self, settings: SocialSettings, http: httpx.AsyncClient):
        prefix = self.platform.value.lower()
        self.http = http
        self.enabled = getattr(settings, f"enable_{prefix}_oauth")
        self.client_id = getattr(settings, f"{prefix}_client_id").strip()
        self.secret = getattr(settings, f"{prefix}_client_secret").get_secret_value()
        self.redirect = settings.social_callback_base.rstrip("/") + f"/{prefix}/callback"
        self.version = settings.meta_graph_version

    @property
    def status(self):
        if not self.client_id or not self.secret.strip():
            return "NOT_CONFIGURED"
        return "READY" if self.enabled else "DISABLED"

    def require_ready(self):
        if self.status != "READY":
            raise ConnectorError(self.status, "OAuth provider unavailable")

    def auth_params(self, verifier):
        return {}

    def get_auth_url(self, state: str, verifier: str) -> str:
        self.require_ready()
        params = {
            self.client_key: self.client_id,
            "redirect_uri": self.redirect,
            "response_type": "code",
            "state": state,
            "scope": self.separator.join(self.scopes),
            **self.auth_params(verifier),
        }
        return self.auth_url + "?" + urlencode(params)

    async def request(self, method, url, token=None, **kwargs):
        headers = {"Authorization": "Bearer " + token} if token else {}
        try:
            r = await self.http.request(
                method, url, headers=headers, follow_redirects=False, **kwargs
            )
        except httpx.HTTPError:
            raise ConnectorError() from None
        if r.status_code == 429:
            raise ConnectorError("RATE_LIMITED")
        if r.status_code == 401:
            raise ConnectorError("REAUTH_REQUIRED")
        try:
            data = r.json() if r.content else {}
        except ValueError:
            raise ConnectorError() from None
        if not isinstance(data, dict):
            raise ConnectorError()
        error = data.get("error")
        code = error.get("code") if isinstance(error, dict) else error
        if code in (4, 17, 32, 613, "rate_limit_exceeded", "quotaExceeded") or (
            isinstance(error, dict)
            and any(
                e.get("reason") in ("quotaExceeded", "rateLimitExceeded")
                for e in error.get("errors", [])
                if isinstance(e, dict)
            )
        ):
            raise ConnectorError("RATE_LIMITED")
        if code in ("invalid_grant", "access_token_invalid", 190):
            raise ConnectorError("REAUTH_REQUIRED")
        if r.status_code == 403 or code in (10, 200, "scope_not_authorized"):
            raise ConnectorError("RESTRICTED")
        if code == 100 and url.endswith("/insights"):
            raise ConnectorError("INSIGHTS_UNAVAILABLE")
        if not r.is_success or (error and code != "ok"):
            raise ConnectorError()
        return data

    def tokens(self, data):
        if not data.get("access_token"):
            raise ConnectorError("REAUTH_REQUIRED")
        scope = data.get("scope", data.get("permissions"))
        if isinstance(scope, str):
            scope = scope.replace(",", " ").split()
        if scope is not None and not set(self.scopes) <= set(scope):
            raise ConnectorError("RESTRICTED", "Required read permissions were not granted")
        expiry = None
        if data.get("expires_in"):
            expiry = datetime.now(UTC) + timedelta(seconds=int(data["expires_in"]))
        return Tokens(data["access_token"], data.get("refresh_token"), expiry, list(self.scopes))

    def credentials(self):
        return {self.client_key: self.client_id, "client_secret": self.secret}

    async def exchange_code(self, code: str, verifier: str) -> Tokens:
        self.require_ready()
        form = {
            **self.credentials(),
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect,
        }
        if self.platform == Platform.YOUTUBE:
            form["code_verifier"] = verifier
        return self.tokens(await self.request("POST", self.token_url, data=form))

    async def refresh_token(self, tokens: Tokens) -> Tokens:
        if not tokens.refresh:
            raise ConnectorError("REAUTH_REQUIRED")
        form = {
            **self.credentials(),
            "grant_type": "refresh_token",
            "refresh_token": tokens.refresh,
        }
        result = self.tokens(await self.request("POST", self.token_url, data=form))
        result.refresh = result.refresh or tokens.refresh
        return result

    @abstractmethod
    async def fetch_profile(self, token: str) -> Profile: ...

    async def fetch_recent_media_insights(self, token: str, profile: Profile) -> Insights:
        return Insights()

    async def revoke(self, tokens: Tokens) -> bool:
        # Some providers only offer revocation from their account settings.
        return False
