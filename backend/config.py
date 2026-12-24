"""Application settings for MarsShotX backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Literal
from pydantic import SecretStr

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    app_timezone: str = "Asia/Kolkata"
    app_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"

    # Supabase
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    next_public_supabase_anon_key: str = ""

    # Local dev JWT secret (used only when Supabase is not configured in development)
    local_jwt_secret: str = "marsshotx-dev-only-secret-change-in-production"

    # ML
    model_directory: str = str(ROOT_DIR / "backend" / "models")
    local_storage_dir: str = str(ROOT_DIR / "backend" / "storage")
    artifact_cache_key: SecretStr = SecretStr("")

    # Multi-Agent AI (Groq API or Ollama via Google ADK + LiteLLM)
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:1.7b"
    adk_agent_timeout_seconds: int = 60

    # Redis + RQ
    redis_url: str = "redis://localhost:6379/0"

    # Email delivery
    email_provider: Literal["resend", "gmail"] = "resend"
    gmail_user: str = ""
    gmail_app_password: SecretStr = SecretStr("")
    resend_api_key: str = ""
    email_from: str = "MarsShotX Healthcare <onboarding@resend.dev>"
    email_dev_preview: bool = True

    @property
    def is_supabase_configured(self) -> bool:
        return bool(
            self.supabase_url
            and self.supabase_service_role_key
            and "your-project" not in self.supabase_url
        )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
