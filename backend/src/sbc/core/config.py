"""Centralized application configuration.

All runtime configuration is read from environment variables (optionally via a
``.env`` file) using ``pydantic-settings``. Nothing secret lives in source code.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, PostgresDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class LogFormat(StrEnum):
    CONSOLE = "console"
    JSON = "json"


def _find_dotenv() -> Path | None:
    """Locate a ``.env`` file in the backend dir or the repository root."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / ".env"
        if candidate.is_file():
            return candidate
        if (parent / ".git").exists():
            break
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SBC_",
        env_file=_find_dotenv(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "SBC Research Platform"
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = False
    log_level: str = "INFO"
    log_format: LogFormat = LogFormat.CONSOLE
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(default_factory=list)

    # Database
    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+psycopg://sbc:sbc_dev_password@localhost:5432/sbc"),
        description="SQLAlchemy URL for the primary database (psycopg 3 driver).",
    )
    test_database_url: PostgresDsn | None = Field(
        default=None,
        description="Database used by the automated test-suite. Dropped and recreated.",
    )
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_echo: bool = False

    # Sensitive wildlife data
    sensitive_coordinate_grid_degrees: float = Field(
        default=0.1,
        gt=0,
        le=5,
        description="Grid size (decimal degrees) used to generalize sensitive coordinates.",
    )

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _require_psycopg_driver(cls, value: PostgresDsn | None) -> PostgresDsn | None:
        if value is not None and value.scheme not in {"postgresql+psycopg", "postgresql"}:
            msg = "Database URLs must use the 'postgresql+psycopg' scheme"
            raise ValueError(msg)
        return value

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def sqlalchemy_database_url(self) -> str:
        return _normalize_url(str(self.database_url))

    @property
    def sqlalchemy_test_database_url(self) -> str:
        if self.test_database_url is not None:
            return _normalize_url(str(self.test_database_url))
        # Default: sibling database named "<db>_test" on the same server.
        url = self.sqlalchemy_database_url
        base, _, name = url.rpartition("/")
        name = name.split("?", 1)[0]
        return f"{base}/{name}_test"


def _normalize_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
