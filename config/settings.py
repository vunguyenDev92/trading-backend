from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)


class LoggingSettings(BaseModel):
    level: str = "INFO"
    format: Literal["json", "text"] = "json"


class ProviderSettings(BaseModel):
    storage: Literal["memory", "json_file"] = "memory"
    ingestion: Literal["unavailable", "postgres"] = "unavailable"


class StorageSettings(BaseModel):
    path: str = "./runtime/storage"


class DatabaseSettings(BaseModel):
    dsn: str = "postgresql+asyncpg://trading:trading@127.0.0.1:5432/trading"
    echo: bool = False
    pool_size: int = Field(default=5, ge=1, le=64)
    max_overflow: int = Field(default=5, ge=0, le=64)
    pool_timeout: float = Field(default=10.0, gt=0)

    @field_validator("dsn")
    @classmethod
    def validate_async_driver(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("database dsn must use the postgresql+asyncpg driver")
        return value


class RedisSettings(BaseModel):
    url: str = "redis://127.0.0.1:6379/0"


class AuthSettings(BaseModel):
    """Bearer tokens accepted on the ingestion endpoints.

    Fails closed: with no token configured every ingestion request is rejected
    with 401 rather than silently accepting any bearer value.

    The raw field is a comma-separated string rather than a sequence on purpose.
    pydantic-settings decodes complex-typed fields with ``json.loads`` before
    any validator runs, so a sequence type would force callers to write
    ``AUTH__INGESTION_TOKENS=["a","b"]`` in the environment.
    """

    ingestion_tokens: str = ""

    @property
    def tokens(self) -> tuple[str, ...]:
        return tuple(
            token
            for token in (part.strip() for part in self.ingestion_tokens.split(","))
            if token
        )


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    app_name: str = "trading-backend"
    version: str = "0.1.0"
    app_env: Literal["local", "development", "staging", "production", "test"] = "local"
    api: ApiSettings = Field(default_factory=ApiSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    providers: ProviderSettings = Field(default_factory=ProviderSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)


@lru_cache
def get_settings() -> AppSettings:
    return AppSettings()
