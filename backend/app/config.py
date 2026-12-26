from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_DB_PATH = BACKEND_DIR / "aerosentinel.db"


class Settings(BaseSettings):
    """Runtime configuration for AeroSentinel loaded from environment or .env."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AeroSentinel"
    app_env: str = "development"

    # LLM / VLM configuration
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    llm_mode: Literal["live", "fallback", "hybrid"] = "hybrid"

    # Storage
    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

    # Networking
    cors_origins: str = "http://localhost:3000"

    # Deterministic security rule thresholds
    after_hours_start: int = Field(default=22, ge=0, le=23)
    after_hours_end: int = Field(default=5, ge=0, le=23)
    loiter_dwell_seconds: int = Field(default=180, ge=0)
    loiter_linearity_threshold: float = Field(default=0.45, ge=0.0, le=1.0)
    alert_cooldown_seconds: int = Field(default=180, ge=0)
    telemetry_stale_window_seconds: float = Field(default=5.0, ge=0.1)
    low_battery_threshold_pct: float = Field(default=20.0, ge=0.0, le=100.0)
    abandoned_object_seconds: int = Field(default=120, ge=0)
    crowd_threshold: int = Field(default=4, ge=2)

    @property
    def cors_origin_list(self) -> list[str]:
        """Return sanitized CORS origins without trailing slashes."""
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
