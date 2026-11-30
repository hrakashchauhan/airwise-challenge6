"""Application configuration loaded cleanly from environment variables."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Resolve the repository-level local environment file from this module rather
# than from the process working directory.  `uvicorn --app-dir backend` is
# normally launched at the repository root, but developers and test tools also
# run the backend from `backend/`; both commands must load the same local
# configuration.  Deployed environments still take precedence through real
# process environment variables.
_LOCAL_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Typed runtime settings for AIRWISE v7 backend."""

    model_config = SettingsConfigDict(
        env_file=_LOCAL_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_env: str = Field(
        default="development",
        validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT"),
    )
    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000, ge=1, le=65535)
    api_version: str = Field(default="1.0.0")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        validation_alias=AliasChoices("CORS_ORIGINS", "CORS_ALLOWED_ORIGINS"),
    )

    # Provider toggles & strict no-demo production stance
    airwise_data_mode: Literal["demo", "auto", "live"] = Field(default="live")
    airwise_enable_cams_forecast: bool = Field(default=True)
    airwise_enable_open_meteo_weather: bool = Field(default=True)
    airwise_open_meteo_non_commercial_confirmed: bool = Field(default=True)
    airwise_demo_fallback_on_error: bool = Field(default=False)
    airwise_enable_live_cpcb: bool = Field(default=False)
    airwise_enable_openaq: bool = Field(default=False)
    airwise_enable_imd_weather: bool = Field(default=False)
    airwise_enable_firms_fire: bool = Field(default=False)

    # Server-only external provider credentials (never logged or exposed to frontend)
    data_gov_in_api_key: SecretStr | None = Field(default=None)
    data_gov_in_resource_id: str | None = Field(default=None)
    cpcb_ogd_api_key: SecretStr | None = Field(default=None)
    cpcb_ogd_resource_id: str | None = Field(default=None)
    openaq_api_key: SecretStr | None = Field(default=None)
    nasa_firms_map_key: SecretStr | None = Field(default=None)
    nasa_firms_source: Literal[
        "VIIRS_SNPP_NRT",
        "VIIRS_SNPP_SP",
        "VIIRS_NOAA20_NRT",
        "VIIRS_NOAA20_SP",
        "VIIRS_NOAA21_NRT",
        "VIIRS_NOAA21_SP",
        "MODIS_NRT",
        "MODIS_SP",
    ] = Field(default="VIIRS_SNPP_NRT")
    openmeteo_air_quality_base_url: str = Field(
        default="https://air-quality-api.open-meteo.com/v1/air-quality"
    )
    openmeteo_weather_base_url: str = Field(
        default="https://api.open-meteo.com/v1/forecast"
    )
    imd_api_key: SecretStr | None = Field(default=None)
    imd_api_email: SecretStr | None = Field(default=None)
    imd_api_password: SecretStr | None = Field(default=None)

    # Geospatial / tile / geocoder configuration (separate from renderer)
    map_tile_provider: Literal["osm_standard", "carto_positron", "custom"] = Field(
        default="osm_standard"
    )
    map_style_url: str = Field(default="")
    map_tile_url: str = Field(default="https://tile.openstreetmap.org/{z}/{x}/{y}.png")
    geocoder_provider: Literal["nominatim", "local_index"] = Field(default="nominatim")
    geocoder_base_url: str = Field(default="https://nominatim.openstreetmap.org")
    geocoder_user_agent: str = Field(default="AIRWISE/1.0 (https://airwise-web.onrender.com)")

    # OpenAI Responses API production configuration (disabled by default until configured)
    openai_api_key: SecretStr | None = Field(default=None)
    openai_model: str | None = Field(default=None)
    openai_chat_enabled: bool = Field(default=False)

    # Clerk primary identity configuration (v7 default)
    clerk_secret_key: SecretStr | None = Field(default=None)
    clerk_issuer_url: str | None = Field(default=None)
    clerk_jwks_url: str | None = Field(default=None)
    clerk_authorized_parties: str = Field(default="")
    clerk_webhook_signing_secret: SecretStr | None = Field(default=None)

    # Supabase PostgreSQL + Data API + legacy Auth verification during staged migration
    supabase_url: str | None = Field(default=None)
    supabase_publishable_key: str | None = Field(default=None)
    supabase_service_role_key: SecretStr | None = Field(default=None)
    supabase_jwt_issuer: str | None = Field(default=None)
    supabase_jwks_url: str | None = Field(default=None)

    # Reliability, rate limits, proxy trust, and cache bounds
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

    @field_validator("openmeteo_air_quality_base_url", "openmeteo_weather_base_url")
    @classmethod
    def validate_open_meteo_endpoint(cls, value: str, info) -> str:
        """Allow only the documented HTTPS Open-Meteo endpoints, preventing SSRF."""
        expected = {
            "openmeteo_air_quality_base_url": (
                "air-quality-api.open-meteo.com",
                "/v1/air-quality",
            ),
            "openmeteo_weather_base_url": ("api.open-meteo.com", "/v1/forecast"),
        }
        expected_host, expected_path = expected[info.field_name]
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme != "https"
            or parsed.hostname != expected_host
            or parsed.port not in (None, 443)
            or parsed.path != expected_path
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Open-Meteo endpoint must match its documented HTTPS host and path.")
        return value.strip()

    def parsed_cors_origins(self) -> list[str]:
        """Return clean list of non-empty CORS origins, rejecting unsafe wildcards."""
        origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return [origin for origin in origins if origin != "*"]

    def parsed_clerk_authorized_parties(self) -> set[str]:
        """Return optional allowlist of authorized Clerk `azp` origins."""
        return {item.strip() for item in self.clerk_authorized_parties.split(",") if item.strip()}

    def resolved_data_gov_key(self) -> str:
        """Resolve OGD API key preferring v7 name with v1 backwards compatibility."""
        for candidate in (self.data_gov_in_api_key, self.cpcb_ogd_api_key):
            if candidate is not None and candidate.get_secret_value().strip():
                return candidate.get_secret_value().strip()
        return ""

    def resolved_data_gov_resource_id(self) -> str:
        """Resolve OGD resource ID preferring v7 name with v1 backwards compatibility."""
        return (self.data_gov_in_resource_id or self.cpcb_ogd_resource_id or "").strip()

    def resolved_openaq_key(self) -> str:
        if self.openaq_api_key is None:
            return ""
        return self.openaq_api_key.get_secret_value().strip()

    def resolved_firms_key(self) -> str:
        if self.nasa_firms_map_key is None:
            return ""
        return self.nasa_firms_map_key.get_secret_value().strip()

    def resolved_imd_api_key(self) -> str:
        return self.imd_api_key.get_secret_value().strip() if self.imd_api_key else ""

    def resolved_imd_api_email(self) -> str:
        return self.imd_api_email.get_secret_value().strip() if self.imd_api_email else ""

    def resolved_imd_api_password(self) -> str:
        return self.imd_api_password.get_secret_value().strip() if self.imd_api_password else ""

    def resolved_clerk_issuer(self) -> str:
        return (self.clerk_issuer_url or "").strip().rstrip("/")

    def resolved_clerk_jwks_url(self) -> str:
        explicit = (self.clerk_jwks_url or "").strip()
        if explicit:
            return explicit
        issuer = self.resolved_clerk_issuer()
        return f"{issuer}/.well-known/jwks.json" if issuer else ""

    def is_demo_allowed(self) -> bool:
        """Production runtime never permits synthetic demo mode (21_NO_DEMO_POLICY)."""
        return self.app_env == "test" and self.airwise_data_mode == "demo"

    def is_test_error_fallback_allowed(self) -> bool:
        """Only allow fixture fallback on error inside explicit test harnesses."""
        return (
            self.app_env == "test"
            and self.airwise_demo_fallback_on_error
            and self.airwise_data_mode != "live"
        )

    def is_openai_configured(self) -> bool:
        """Return True only when runtime AI is explicitly enabled with key and model."""
        if not self.openai_chat_enabled:
            return False
        key_val = self.openai_api_key.get_secret_value().strip() if self.openai_api_key else ""
        model_val = self.openai_model.strip() if self.openai_model else ""
        return bool(key_val and model_val)

    def is_ai_configured(self) -> bool:
        """Backwards-compatible alias for OpenAI runtime enablement."""
        return self.is_openai_configured()

    def is_clerk_configured(self) -> bool:
        """Return True when Clerk JWT issuer/JWKS verification is configured."""
        return bool(self.resolved_clerk_issuer() and self.resolved_clerk_jwks_url())

    def is_clerk_webhook_configured(self) -> bool:
        """Return True when Clerk Svix webhook signing secret is set."""
        return bool(self.clerk_webhook_signing_secret and self.clerk_webhook_signing_secret.get_secret_value().strip())

    def resolved_clerk_secret_key(self) -> str:
        return self.clerk_secret_key.get_secret_value().strip() if self.clerk_secret_key else ""

    def resolved_clerk_webhook_secret(self) -> str:
        return self.clerk_webhook_signing_secret.get_secret_value().strip() if self.clerk_webhook_signing_secret else ""

    def resolved_service_role_key(self) -> str:
        return self.supabase_service_role_key.get_secret_value().strip() if self.supabase_service_role_key else ""

    def is_auth_configured(self) -> bool:
        """Return True when Clerk primary auth or Supabase fallback JWT verification is configured."""
        return self.is_supabase_auth_configured()

    def is_supabase_auth_configured(self) -> bool:
        """Return True when either Clerk or legacy Supabase JWT verification is configured."""
        if self.is_clerk_configured():
            return True
        jwks = (self.supabase_jwks_url or "").strip()
        issuer = (self.supabase_jwt_issuer or "").strip()
        url = (self.supabase_url or "").strip()
        return bool(jwks and (issuer or url))

    def is_supabase_db_configured(self) -> bool:
        """Return True when auth verification and Supabase Data API settings are present."""
        url = (self.supabase_url or "").strip()
        pub_key = (self.supabase_publishable_key or "").strip()
        return bool(self.is_supabase_auth_configured() and url and pub_key)


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance for runtime dependency injection."""
    return Settings()
