from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

LOCAL_DATABASE = "postgresql+asyncpg://englishwords@127.0.0.1:5432/englishwords"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), extra="ignore", hide_input_in_errors=True
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "Essential English Words"
    app_version: str = "2.0.0"
    database_url: str = Field(default=LOCAL_DATABASE, repr=False)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout: float = Field(default=10, gt=0, le=60)
    session_hours: int = Field(default=168, ge=1, le=720)
    cookie_secure: bool = False
    allowed_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]
    trusted_hosts: list[str] = ["localhost", "127.0.0.1", "testserver"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    dictionary_provider: Literal["free", "ninjas", "disabled"] = "free"
    dictionary_api_key: SecretStr = SecretStr("")
    dictionary_result_limit: int = Field(default=3, ge=1, le=20)
    tts_api_key: SecretStr = SecretStr("")
    external_connect_timeout: float = Field(default=2, gt=0, le=10)
    external_read_timeout: float = Field(default=3, gt=0, le=20)
    external_cache_seconds: int = Field(default=3600, ge=0, le=86400)
    provider_limit: int = Field(default=30, ge=1, le=300)
    auth_limit: int = Field(default=12, ge=2, le=200)
    auth_window_seconds: int = Field(default=900, ge=10, le=3600)
    request_max_bytes: int = Field(default=16384, ge=2048, le=65536)

    @field_validator("allowed_origins")
    @classmethod
    def validate_origins(cls, origins: list[str]) -> list[str]:
        if not origins:
            raise ValueError("Configure at least one browser origin")
        for origin in origins:
            parts = urlsplit(origin)
            if (
                parts.scheme not in {"https", "http"}
                or not parts.hostname
                or parts.username is not None
                or parts.path
                or parts.query
                or parts.fragment
                or "*" in origin
            ):
                raise ValueError("Each browser origin must be an absolute origin without a path")
        return origins

    @model_validator(mode="after")
    def validate_deployment(self) -> Self:
        try:
            url = make_url(self.database_url)
        except (ArgumentError, ValueError):
            raise ValueError("DATABASE_URL must be an async PostgreSQL connection URL") from None
        if url.drivername != "postgresql+asyncpg" or not url.database:
            raise ValueError("DATABASE_URL must use postgresql+asyncpg and name a database")
        if not self.trusted_hosts or "*" in self.trusted_hosts:
            raise ValueError("Configure explicit trusted hosts")
        if self.dictionary_provider == "ninjas" and not self.dictionary_api_key.get_secret_value():
            raise ValueError("The ninjas dictionary provider requires DICTIONARY_API_KEY")
        if self.app_env == "production":
            local_hosts = {"localhost", "127.0.0.1", "testserver"}
            if (
                not self.cookie_secure
                or any(not origin.startswith("https://") for origin in self.allowed_origins)
                or not set(self.trusted_hosts).difference(local_hosts)
                or self.database_url == LOCAL_DATABASE
                or not url.password
                # Reject the fallback password documented for a local Compose database.
                or url.password == "local-development-password"  # nosec B105
            ):
                raise ValueError(
                    "Production requires secure cookies, HTTPS origins, a public trusted host "
                    "and an explicit password-authenticated database URL"
                )
        return self
