"""Shared pytest fixtures for AIRWISE backend tests (zero live network)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.main import create_app


def make_open_meteo_payload(
    *,
    hours: int = 48,
    pm25_value: float | None = 78.4,
    pm10_value: float | None = 132.1,
    no2_value: float | None = 38.0,
    o3_value: float | None = 44.0,
    so2_value: float | None = 12.0,
    co_value: float | None = 620.0,
) -> dict[str, Any]:
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    times = [(now_hour + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)]
    return {
        "latitude": 28.625,
        "longitude": 77.25,
        "generationtime_ms": 1.2,
        "utc_offset_seconds": 0,
        "timezone": "UTC",
        "timezone_abbreviation": "UTC",
        "elevation": 216.0,
        "hourly_units": {
            "time": "iso8601",
            "pm2_5": "μg/m³",
            "pm10": "μg/m³",
            "nitrogen_dioxide": "μg/m³",
            "ozone": "μg/m³",
            "sulphur_dioxide": "μg/m³",
            "carbon_monoxide": "μg/m³",
        },
        "hourly": {
            "time": times,
            "pm2_5": [pm25_value for _ in range(hours)],
            "pm10": [pm10_value for _ in range(hours)],
            "nitrogen_dioxide": [no2_value for _ in range(hours)],
            "ozone": [o3_value for _ in range(hours)],
            "sulphur_dioxide": [so2_value for _ in range(hours)],
            "carbon_monoxide": [co_value for _ in range(hours)],
        },
    }


def make_test_settings(**overrides: Any) -> Settings:
    """Build deterministic test Settings without reading workspace .env files."""
    defaults: dict[str, Any] = {
        "app_env": "test",
        "airwise_data_mode": "live",
        "airwise_enable_cams_forecast": False,
        "airwise_enable_open_meteo_weather": False,
        "airwise_enable_live_cpcb": False,
        "airwise_enable_openaq": False,
        "airwise_enable_firms_fire": False,
        "openai_chat_enabled": False,
        "upstream_retry_base_delay_seconds": 0.0,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)


@pytest.fixture(autouse=True)
def _isolate_settings_from_dotenv(monkeypatch: pytest.MonkeyPatch):
    """Prevent workspace .env files from leaking into unit tests regardless of CWD."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)


@pytest.fixture
def demo_settings() -> Settings:
    return make_test_settings(
        airwise_data_mode="demo",
    )


@pytest.fixture
def demo_app(demo_settings: Settings):
    return create_app(demo_settings)


def json_transport(status_code: int, payload: Any) -> httpx.MockTransport:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, content=json.dumps(payload).encode("utf-8"))

    return httpx.MockTransport(handler)
