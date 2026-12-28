from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str
    redis_url: str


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
    neo4j_url: str = "bolt://127.0.0.1:7687"
    neo4j_user: str = "neo4j"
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
