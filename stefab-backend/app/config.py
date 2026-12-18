"""Application settings.

Every connection detail comes from the environment so the same build runs
against a local PostgreSQL instance (Stefab on-premise) or Neon in the cloud.
Switching databases is a DATABASE_URL change only.
"""

import json
from functools import lru_cache
from typing import List, Literal, Optional, Union

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    HF_TOKEN: Optional[SecretStr] = None
    # Preferred planning series. Both models are evaluated on each cache miss.
    CHRONOS_RUNTIME: Literal["torch", "onnx"] = "torch"
    CHRONOS_ENABLED: bool = True
    CHRONOS_MODEL_ID: Literal["amazon/chronos-bolt-tiny", "amazon/chronos-2"] = "amazon/chronos-bolt-tiny"

    # ------------------------------------------------------------------
    # Database
    # ------------------------------------------------------------------
    # Runtime connection: use the least-privileged application role
    # (stefab_app) in production.
    DATABASE_URL: str = "postgresql://stefab_app:change_me@localhost:5432/stefab_planning"
    # Optional owner connection used ONLY by Alembic migrations. When unset,
    # migrations fall back to DATABASE_URL (handy for the Neon demo).
    MIGRATION_DATABASE_URL: Optional[str] = None
    # Optional explicit SSL mode. Leave blank for local PostgreSQL; the value
    # in DATABASE_URL always wins (Neon URLs already carry sslmode=require).
    DB_SSLMODE: Optional[str] = None
    DB_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0, le=200)
    DB_POOL_TIMEOUT_SECONDS: int = Field(default=30, ge=1, le=300)
    DB_POOL_RECYCLE_SECONDS: int = Field(default=1800, ge=60)
    DB_CONNECT_TIMEOUT_SECONDS: int = Field(default=10, ge=1, le=120)
    DB_STARTUP_MAX_WAIT_SECONDS: int = Field(default=60, ge=1, le=600)
    DB_STARTUP_RETRY_INTERVAL_SECONDS: float = Field(default=2.0, ge=0.1, le=30)
    DB_APPLICATION_NAME: str = "stefab-planning-api"
    DB_STATEMENT_TIMEOUT_MS: int = Field(default=0, ge=0)
    DB_REQUIRE_NON_SUPERUSER: bool = False
    SQL_ECHO: bool = False

    # ------------------------------------------------------------------
    # Security & Tokens
    # ------------------------------------------------------------------
    SECRET_KEY: str = "stefab_super_secret_jwt_key_2026_production_grade_change_me_987654321"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    # Brute-force protection: consecutive failures before a temporary lockout.
    LOGIN_MAX_FAILED_ATTEMPTS: int = Field(default=5, ge=3, le=20)
    LOGIN_LOCKOUT_MINUTES: int = Field(default=15, ge=1, le=1440)
    LOGIN_RATE_LIMIT: str = "10/minute"
    # Reject oversized JSON bodies before they reach a handler (imports have their
    # own, larger limit in IMPORT_MAX_FILE_SIZE_MB).
    MAX_REQUEST_BODY_MB: int = Field(default=2, ge=1, le=50)
    # HSTS is only sent over HTTPS (or when explicitly enabled for a TLS proxy).
    SECURITY_HSTS_SECONDS: int = Field(default=31536000, ge=0)
    SECURITY_HEADERS_ENABLED: bool = True

    # ------------------------------------------------------------------
    # Caching
    # ------------------------------------------------------------------
    REDIS_URL: str = "redis://localhost:6379/0"
    FORECAST_CACHE_TTL_SECONDS: int = 43200  # 12 hours
    CACHE_PREFIX: str = "stefab:cache"

    # ------------------------------------------------------------------
    # Imports
    # ------------------------------------------------------------------
    IMPORT_MAX_FILE_SIZE_MB: int = Field(default=25, ge=1, le=200)
    IMPORT_MAX_ROWS: int = Field(default=50000, ge=1, le=1000000)
    IMPORT_MAX_INVALID_RATIO: float = Field(default=0.20, ge=0.0, le=1.0)

    # ------------------------------------------------------------------
    # Forecasting workers
    # ------------------------------------------------------------------
    FORECAST_LOCK_TIMEOUT_SECONDS: int = Field(default=120, ge=1, le=1800)
    FORECAST_RECOMPUTE_ON_IMPORT: bool = True

    # ------------------------------------------------------------------
    # App Environment
    # ------------------------------------------------------------------
    APP_ENV: str = "development"
    APP_TIMEZONE: str = "Asia/Kolkata"
    CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
    ]
    # Host-header allowlist. Empty (or "*") means no restriction, which keeps
    # loopback, LAN and tunnel access working on a fresh install. Set it to the
    # public hostname plus localhost once that hostname is fixed.
    ALLOWED_HOSTS: Union[List[str], str] = []
    RATE_LIMIT_PER_MINUTE: int = 60

    # ------------------------------------------------------------------
    # Initial seed credentials (read from env; never used for auth at runtime)
    # ------------------------------------------------------------------
    SEED_ADMIN_EMAIL: str = "admin@stefab.in"
    SEED_ADMIN_PASSWORD: str = ""
    SEED_ADMIN_NAME: str = "System Administrator"
    SEED_PRODUCTION_MANAGER_EMAIL: str = "production@stefab.in"
    SEED_PRODUCTION_MANAGER_PASSWORD: str = ""
    SEED_PRODUCTION_MANAGER_NAME: str = "Production Manager"

    # ------------------------------------------------------------------
    # Multi-branch
    # ------------------------------------------------------------------
    # Existing operational rows are backfilled to this branch on migration.
    # Production is in Delhi by default.
    DEFAULT_BRANCH_CODE: str = "DEL"

    @field_validator("CORS_ORIGINS", "ALLOWED_HOSTS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            return v
        return ["*"]

    @field_validator("DB_SSLMODE", "MIGRATION_DATABASE_URL", mode="before")
    @classmethod
    def blank_string_to_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
