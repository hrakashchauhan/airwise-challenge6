"""Configuration aliasing and outbound-provider endpoint safety tests."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from app.adapters.base import AdapterHealth
from app.adapters.provider_registry import build_source_status_items, openai_initial_source_status
from app.config import Settings


def test_supplied_backend_env_aliases_load_from_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / "backend.env"
    env_file.write_text(
        "ENVIRONMENT=production\n"
        "CORS_ALLOWED_ORIGINS=https://airwise-web.onrender.com,http://localhost:5173\n"
        "NASA_FIRMS_SOURCE=VIIRS_NOAA21_NRT\n",
        encoding="utf-8",
    )
    for name in ("APP_ENV", "ENVIRONMENT", "CORS_ORIGINS", "CORS_ALLOWED_ORIGINS", "NASA_FIRMS_SOURCE"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=env_file)

    assert settings.app_env == "production"
    assert settings.parsed_cors_origins() == [
        "https://airwise-web.onrender.com",
        "http://localhost:5173",
    ]
    assert settings.nasa_firms_source == "VIIRS_NOAA21_NRT"


def test_process_environment_overrides_env_file_aliases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / "backend.env"
    env_file.write_text(
        "ENVIRONMENT=development\nCORS_ALLOWED_ORIGINS=https://stale.example\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "https://current.example")

    settings = Settings(_env_file=env_file)

    assert settings.app_env == "production"
    assert settings.parsed_cors_origins() == ["https://current.example"]


def test_open_meteo_endpoint_fields_accept_only_documented_https_endpoints() -> None:
    settings = Settings(
        _env_file=None,
        openmeteo_air_quality_base_url="https://air-quality-api.open-meteo.com/v1/air-quality",
        openmeteo_weather_base_url="https://api.open-meteo.com/v1/forecast",
    )

    assert settings.openmeteo_air_quality_base_url.startswith("https://air-quality-api.open-meteo.com/")
    assert settings.openmeteo_weather_base_url.startswith("https://api.open-meteo.com/")


@pytest.mark.parametrize(
    "field,value",
    [
        ("openmeteo_air_quality_base_url", "http://air-quality-api.open-meteo.com/v1/air-quality"),
        ("openmeteo_air_quality_base_url", "https://attacker.example/v1/air-quality"),
        ("openmeteo_air_quality_base_url", "https://air-quality-api.open-meteo.com/v1/air-quality?target=internal"),
        ("openmeteo_weather_base_url", "https://api.open-meteo.com.evil.example/v1/forecast"),
        ("openmeteo_weather_base_url", "https://user:pass@api.open-meteo.com/v1/forecast"),
    ],
)
def test_open_meteo_endpoint_rejects_untrusted_urls(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


def test_nasa_firms_source_is_limited_to_supported_products() -> None:
    settings = Settings(_env_file=None, nasa_firms_source="MODIS_NRT")
    assert settings.nasa_firms_source == "MODIS_NRT"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, nasa_firms_source="UNSUPPORTED_SOURCE")


def test_paid_ai_remains_disabled_until_explicitly_enabled() -> None:
    configured_but_disabled = Settings(
        _env_file=None,
        openai_api_key=SecretStr("test-only-key"),
        openai_model="test-model",
    )
    assert not configured_but_disabled.is_openai_configured()

    explicitly_enabled = Settings(
        _env_file=None,
        openai_api_key=SecretStr("test-only-key"),
        openai_model="test-model",
        openai_chat_enabled=True,
    )
    assert explicitly_enabled.is_openai_configured()


def test_openai_flag_without_server_key_remains_unconfigured() -> None:
    settings = Settings(
        _env_file=None,
        openai_api_key=None,
        openai_model="gpt-5.4-mini",
        openai_chat_enabled=True,
    )

    status = openai_initial_source_status(settings)

    assert not settings.is_openai_configured()
    assert status.status == "disabled"
    assert status.configuration == "missing"
    assert status.authentication == "missing"


def test_settings_repr_redacts_secret_fields() -> None:
    marker = "test-only-secret-marker"
    settings = Settings(_env_file=None, data_gov_in_api_key=SecretStr(marker))

    assert marker not in repr(settings)
    assert marker not in str(settings)


def test_openai_configuration_is_not_reported_as_verified_availability() -> None:
    settings = Settings(
        _env_file=None,
        openai_api_key=SecretStr("test-only-key"),
        openai_model="test-model",
        openai_chat_enabled=True,
    )
    def disabled_adapter(name: str) -> SimpleNamespace:
        return SimpleNamespace(
            provider_name=name,
            health=lambda: AdapterHealth(provider=name, status="disabled", note="Disabled in test."),
        )

    items = build_source_status_items(
        settings=settings,
        cams_health=AdapterHealth(provider="open_meteo_cams", status="disabled", note="Disabled in test."),
        cpcb_adapter=disabled_adapter("cpcb_ogd"),
        openaq_adapter=disabled_adapter("openaq_v3"),
        weather_adapter=disabled_adapter("open_meteo_weather"),
        firms_adapter=disabled_adapter("nasa_firms"),
        geocoder_adapter=disabled_adapter("nominatim_geocoder"),
    )
    openai = next(item for item in items if item.provider == "openai_responses")

    assert openai.status == "loading"
    assert "not yet been verified" in (openai.note or "")
    assert "test-only-key" not in openai.model_dump_json()
