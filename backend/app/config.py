"""Application configuration loaded from environment variables."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for AIRWISE backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000, ge=1, le=65535)
    api_version: str = Field(default="1.0.0")
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Data source toggles and fallback policy
    airwise_data_mode: Literal["demo", "auto", "live"] = Field(default="auto")
    airwise_enable_cams_forecast: bool = Field(default=True)
    airwise_demo_fallback_on_error: bool = Field(default=True)
    airwise_enable_live_cpcb: bool = Field(default=False)
    airwise_enable_openaq: bool = Field(default=False)
    airwise_enable_imd_weather: bool = Field(default=False)

    # Optional external credentials (server-side only; never logged or exposed)
    cpcb_ogd_api_key: SecretStr | None = Field(default=None)
    cpcb_ogd_resource_id: str | None = Field(default=None)
    openaq_api_key: SecretStr | None = Field(default=None)
    imd_api_token: SecretStr | None = Field(default=None)

    # Optional server-side OpenAI Responses API (disabled by default)
    openai_api_key: SecretStr | None = Field(default=None)
    openai_model: str | None = Field(default=None)
    openai_chat_enabled: bool = Field(default=False)

    # Optional Supabase Auth/JWKS settings (fail-closed if unconfigured)
    supabase_url: str | None = Field(default=None)
    supabase_publishable_key: str | None = Field(default=None)
    supabase_service_role_key: SecretStr | None = Field(default=None)
    supabase_jwt_issuer: str | None = Field(default=None)
    supabase_jwks_url: str | None = Field(default=None)

    # Reliability, rate limits, proxy trust, and cache limits
    upstream_timeout_seconds: float = Field(default=10.0, gt=0.1, le=60.0)
    upstream_max_retries: int = Field(default=2, ge=0, le=3)
    upstream_retry_base_delay_seconds: float = Field(default=0.25, ge=0.0, le=5.0)
    max_chat_requests_per_minute: int = Field(default=8, ge=1, le=120)
    max_global_chat_requests_per_minute: int = Field(default=60, ge=1, le=2000)
    max_chat_requests_per_user_per_day: int = Field(default=50, ge=1, le=1000)
    max_guest_ai_requests_per_day: int = Field(default=10, ge=1, le=200)
    openai_max_output_tokens: int = Field(default=600, ge=150, le=2000)
    openai_timeout_seconds: float = Field(default=15.0, gt=1.0, le=60.0)
    openai_max_retries: int = Field(default=1, ge=0, le=2)
    trust_proxy_headers: bool = Field(default=False)
    trusted_proxy_cidrs: str = Field(
        default="10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.1/32,::1/128"
    )
    max_history_page_size: int = Field(default=50, ge=1, le=100)
    max_request_body_bytes: int = Field(default=65536, ge=1024, le=1048576)
    log_level: str = Field(default="INFO")
    cache_fresh_ttl_seconds: int = Field(default=900, ge=1, le=86400)
    cache_stale_ttl_seconds: int = Field(default=21600, ge=60, le=604800)
    cache_max_entries: int = Field(default=256, ge=8, le=4096)

    def parsed_cors_origins(self) -> list[str]:
        """Return clean list of non-empty CORS origins, rejecting unsafe wildcards."""
        origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return [origin for origin in origins if origin != "*"]

    def is_ai_configured(self) -> bool:
        """Return True only when runtime AI is explicitly enabled with key and model."""
        if not self.openai_chat_enabled:
            return False
        key_val = self.openai_api_key.get_secret_value().strip() if self.openai_api_key else ""
        model_val = self.openai_model.strip() if self.openai_model else ""
        return bool(key_val and model_val)

    def is_supabase_auth_configured(self) -> bool:
        """Return True only when Supabase JWKS/issuer verification settings are present."""
        jwks = (self.supabase_jwks_url or "").strip()
        issuer = (self.supabase_jwt_issuer or "").strip()
        url = (self.supabase_url or "").strip()
        return bool(jwks and (issuer or url))

    def is_supabase_db_configured(self) -> bool:
        """Return True when Supabase Auth verification and Data API settings are configured."""
        url = (self.supabase_url or "").strip()
        pub_key = (self.supabase_publishable_key or "").strip()
        return bool(self.is_supabase_auth_configured() and url and pub_key)


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance for runtime dependency injection."""
    return Settings()
