from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


def normalize_database_url(value: str) -> str:
    url = make_url(value)
    if url.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"}:
        return value
    params = dict(url.query)
    mode = params.pop("sslmode", None)
    binding = params.pop("channel_binding", None)
    if mode:
        params["ssl"] = mode
    if (url.host or "").endswith(".neon.tech"):
        # asyncpg has no channel_binding argument. Authenticate the server certificate.
        params["ssl"] = "verify-full"
        if "-pooler." in url.host:
            params["prepared_statement_cache_size"] = "0"
    elif binding == "require":
        raise ValueError("Required channel binding is unsupported by asyncpg")
    return url.set(drivername="postgresql+asyncpg", query=params).render_as_string(
        hide_password=False
    )


class WebSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    environment: str = "development"
    cors_origins: str = ""

    @property
    def origins(self) -> list[str]:
        result = []
        for token in self.cors_origins.split(","):
            origin = token.strip().rstrip("/")
            if not origin:
                continue
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or "*" in origin
                or (self.environment == "production" and parsed.scheme != "https")
            ):
                raise ValueError("CORS requires explicit browser origins")
            result.append(origin)
        return result


class Settings(WebSettings):
    database_url: str = Field(repr=False)
    redis_url: str = Field(repr=False)
    _normalize = field_validator("database_url")(normalize_database_url)


class EncryptionSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    aes_256_token_key: SecretStr

    @model_validator(mode="after")
    def key_length(self):
        key = self.aes_256_token_key.get_secret_value()
        if len(key) != 64 or len(bytes.fromhex(key)) != 32:
            raise ValueError("AES key must be 32 bytes in hex")
        return self


class SecuritySettings(EncryptionSettings):
    environment: str = "development"
    jwt_access_secret: SecretStr
    jwt_refresh_secret: SecretStr
    cookie_secure: bool = False
    google_login_client_id: str = ""
    conversion_webhook_secret: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def valid_secrets(self):
        keys = [
            value.get_secret_value()
            for value in (self.jwt_access_secret, self.jwt_refresh_secret, self.aes_256_token_key)
        ]
        if len(set(keys)) != 3 or any(
            len(key.encode()) < 32 or key.startswith("GENERATE_") for key in keys
        ):
            raise ValueError("Provide three distinct secrets of at least 32 bytes")
        return self


class IntelligenceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    graph_backend: Literal["postgres", "neo4j"] = "postgres"
    graph_namespace: str = Field(default="spend-it-right", min_length=1, max_length=100)
    neo4j_url: str = Field(
        "bolt://127.0.0.1:7687", validation_alias=AliasChoices("neo4j_url", "NEO4J_URI")
    )
    neo4j_user: str = Field("neo4j", validation_alias=AliasChoices("neo4j_user", "NEO4J_USERNAME"))
    neo4j_password: SecretStr = SecretStr("")
    meta_ad_library_token: SecretStr = SecretStr("")
    meta_ad_search_terms: str = ""
    meta_ad_country: str = Field(default="IN", pattern="^[A-Z]{2}$")
    meta_graph_version: str = Field(default="v27.0", pattern=r"^v[0-9]+\.[0-9]+$")
    recalibration_threshold: float = Field(default=0.30, gt=0, allow_inf_nan=False)
    meta_ad_token_present: str = ""
    meta_ad_terms_present: str = ""

    @property
    def ads_configured(self) -> bool:
        # Compose keeps the ad credentials on the worker.
        return bool(
            (self.meta_ad_library_token.get_secret_value() and self.meta_ad_search_terms)
            or (self.meta_ad_token_present == "yes" and self.meta_ad_terms_present == "yes")
        )
