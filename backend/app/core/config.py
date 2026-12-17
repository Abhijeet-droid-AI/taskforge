"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root: backend/app/core/config.py -> parents[3]
_REPO_ROOT = Path(__file__).resolve().parents[3]

_DEV_SECRETS = {"", "change-me-to-a-long-random-secret", "dev-only-secret-change-me"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "TaskForge API"
    api_v1_prefix: str = "/api/v1"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql+psycopg://taskforge:taskforge@localhost:5432/taskforge"
    test_database_url: str | None = None

    # Authentication
    jwt_secret_key: str = "dev-only-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    cookie_name: str = "taskforge_access_token"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Login rate limiting (per client IP and email)
    login_rate_limit: int = 5
    login_rate_limit_window_seconds: int = 60

    # Authorization (PBAC)
    # Path to a YAML policy file. Default: app/authorization/policies.yaml
    authorization_policy_path: str | None = None

    # CORS (comma-separated origins)
    cors_origins: str = "http://localhost:3000"

    @field_validator("log_level")
    @classmethod
    def _upper_log_level(cls, value: str) -> str:
        return value.upper()

    @model_validator(mode="after")
    def _validate_production_safety(self) -> "Settings":
        if self.environment == "production":
            if self.jwt_secret_key in _DEV_SECRETS or len(self.jwt_secret_key) < 32:
                raise ValueError("JWT_SECRET_KEY must be a strong secret (32+ chars) in production.")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
