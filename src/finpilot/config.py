"""Application configuration loaded from environment variables.

Never hardcode API keys or Gemini model identifiers throughout the codebase;
all AI configuration flows from `Settings`.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for FinPilot AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Primary AI Provider (Google Gemini API) ---
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    ai_provider_mode: Literal["gemini_api", "vertex_ai"] = Field(
        default="gemini_api",
        alias="AI_PROVIDER_MODE",
    )
    gcp_project_id: str = Field(default="", alias="GCP_PROJECT_ID")
    gcp_location: str = Field(default="us-central1", alias="GCP_LOCATION")

    # --- Model Identifiers (configured via env, never hardcoded in agents) ---
    gemini_model: str = Field(default="gemini-4-hydrogen", alias="GEMINI_MODEL")
    gemini_fallback_model: str = Field(
        default="gemini-3.5-flash-lite",
        alias="GEMINI_FALLBACK_MODEL",
    )
    gemini_reasoning_model: str = Field(
        default="gemini-4-neon",
        alias="GEMINI_REASONING_MODEL",
    )
    gemini_fast_model: str = Field(
        default="gemini-3.5-flash-lite",
        alias="GEMINI_FAST_MODEL",
    )
    gemini_document_model: str = Field(
        default="gemini-4-hydrogen",
        alias="GEMINI_DOCUMENT_MODEL",
    )
    gemini_summarization_model: str = Field(
        default="gemini-3.5-flash-lite",
        alias="GEMINI_SUMMARIZATION_MODEL",
    )

    # --- Reliability & Cost Controls ---
    gemini_timeout_seconds: float = Field(default=60.0, alias="GEMINI_TIMEOUT_SECONDS")
    gemini_max_retries: int = Field(default=3, alias="GEMINI_MAX_RETRIES")
    gemini_retry_base_delay_seconds: float = Field(
        default=1.0,
        alias="GEMINI_RETRY_BASE_DELAY_SECONDS",
    )
    gemini_rate_limit_rpm: int = Field(default=60, alias="GEMINI_RATE_LIMIT_RPM")
    gemini_cache_ttl_seconds: int = Field(default=300, alias="GEMINI_CACHE_TTL_SECONDS")
    gemini_enable_cache: bool = Field(default=True, alias="GEMINI_ENABLE_CACHE")

    # --- Database & Storage ---
    database_url: str = Field(
        default="sqlite:///./finpilot.db",
        alias="DATABASE_URL",
    )
    document_storage_dir: Path = Field(
        default=Path("./data/uploads"),
        alias="DOCUMENT_STORAGE_DIR",
    )

    # --- Security & Auth ---
    jwt_secret_key: str = Field(
        default="finpilot-dev-secret-change-in-prod-min-32-bytes",
        alias="JWT_SECRET_KEY",
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_expire_minutes: int = Field(default=480, alias="JWT_EXPIRE_MINUTES")

    # --- Application ---
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        alias="CORS_ORIGINS",
    )

    def resolve_model_for_task(self, task_profile: str) -> str:
        """Return configured model ID for a given task complexity profile."""
        mapping = {
            "complex_reasoning": self.gemini_reasoning_model,
            "fast_conversational": self.gemini_fast_model,
            "document_extraction": self.gemini_document_model,
            "summarization": self.gemini_summarization_model,
            "default": self.gemini_model,
        }
        return mapping.get(task_profile, self.gemini_model)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
