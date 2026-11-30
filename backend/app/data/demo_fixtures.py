"""Deterministic, explicitly fictional demo fixtures marked DEMO — NOT LIVE DATA."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from app.data.city_presets import resolve_coarse_display_name
from app.schemas.api import (
    AirSummary,
    ForecastPoint,
    ForecastResponse,
    LocationInfo,
    PollutantValue,
    SourceMetadata,
)

DEMO_BANNER_PREFIX = "DEMO — NOT LIVE DATA"

# Fixed fictional base timestamp so demo payloads remain deterministic in tests
# and clearly distinct from live retrieval timestamps.
_DEMO_SAMPLE_BASE_UTC = datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc)


def _demo_source() -> SourceMetadata:
    return SourceMetadata(
        provider="demo_fixture",
        source_name="DEMO — NOT LIVE DATA (AIRWISE Fictional Sample Fixture)",
        data_kind="demo_fixture",
        model_name="fictional_sample_v1",
        grid_resolution_km=None,
        time_step_hours=3.0,
        source_url="https://example.invalid/airwise-demo-fixture",
        licence_note="DEMO — NOT LIVE DATA: Explicitly fictional sample records for demonstration and fallback only.",
    )


def _demo_limitations(extra: str | None = None) -> list[str]:
    items = [
        "DEMO — NOT LIVE DATA: Fictional sample fixture shown because live data is disabled or unavailable. Do not use for real-world exposure decisions.",
        "Demo records are deterministic test fixtures and are never ground-station observations or official Indian CPCB AQI.",
        "Indoor air concentration is unknown without an indoor monitor.",
    ]
    if extra:
        items.append(extra)
    return items


# Fictional baseline concentration profiles (ug/m3) by approximate city region
_CITY_PROFILES: dict[str, dict[str, float | None]] = {
    "Delhi": {"pm2_5": 112.0, "pm10": 195.0, "no2": 48.0, "o3": 36.0, "so2": 14.0, "co": 920.0},
    "Patna": {"pm2_5": 96.0, "pm10": 168.0, "no2": 34.0, "o3": 40.0, "so2": 11.0, "co": 780.0},
    "Lucknow": {"pm2_5": 88.0, "pm10": 154.0, "no2": 31.0, "o3": 42.0, "so2": 10.0, "co": 710.0},
    "Kolkata": {"pm2_5": 74.0, "pm10": 128.0, "no2": 38.0, "o3": 44.0, "so2": 13.0, "co": 680.0},
    "Mumbai": {"pm2_5": 48.0, "pm10": 92.0, "no2": 32.0, "o3": 46.0, "so2": 12.0, "co": 540.0},
    "Bengaluru": {"pm2_5": 31.0, "pm10": 62.0, "no2": 26.0, "o3": 52.0, "so2": 8.0, "co": 430.0},
    "Kochi": {"pm2_5": 24.0, "pm10": 48.0, "no2": 18.0, "o3": 39.0, "so2": 7.0, "co": 360.0},
    "Chennai": {"pm2_5": 34.0, "pm10": 68.0, "no2": 24.0, "o3": 47.0, "so2": 9.0, "co": 410.0},
    "Hyderabad": {"pm2_5": 42.0, "pm10": 82.0, "no2": 27.0, "o3": 49.0, "so2": 9.0, "co": 470.0},
    "Ahmedabad": {"pm2_5": 64.0, "pm10": 126.0, "no2": 33.0, "o3": 50.0, "so2": 15.0, "co": 610.0},
    "Jaipur": {"pm2_5": 68.0, "pm10": 138.0, "no2": 29.0, "o3": 48.0, "so2": 10.0, "co": 580.0},
    "Pune": {"pm2_5": 39.0, "pm10": 78.0, "no2": 25.0, "o3": 45.0, "so2": 8.0, "co": 450.0},
    "Thiruvananthapuram": {"pm2_5": 19.0, "pm10": 38.0, "no2": 14.0, "o3": 35.0, "so2": None, "co": 320.0},
}

_DEFAULT_PROFILE: dict[str, float | None] = {
    "pm2_5": 45.0,
    "pm10": 85.0,
    "no2": 25.0,
    "o3": 42.0,
    "so2": 9.0,
    "co": 480.0,
}


def _select_profile(display_name: str | None) -> dict[str, float | None]:
    if display_name:
        city = display_name.split(",", 1)[0].strip()
        if city in _CITY_PROFILES:
            return _CITY_PROFILES[city]
    return _DEFAULT_PROFILE


def _build_pollutants(profile: dict[str, float | None], valid_time: datetime, factor: float = 1.0) -> list[PollutantValue]:
    order = ("pm2_5", "pm10", "no2", "o3", "so2", "co")
    values: list[PollutantValue] = []
    for name in order:
        raw = profile.get(name)
        scaled = round(raw * factor, 1) if raw is not None else None
        note = "Fictional demo sample value." if scaled is not None else "Demo sample intentionally omits this pollutant (null)."
        values.append(
            PollutantValue(
                pollutant=name,  # type: ignore[arg-type]
                value=scaled,
                unit="μg/m³",
                averaging_period="demo_sample_1h",
                valid_time=valid_time,
                quality_note=note,
            )
        )
    return values


def build_demo_summary(latitude: float, longitude: float, *, fallback_reason: str | None = None) -> AirSummary:
    """Return a deterministic, explicitly labelled demo AirSummary."""
    display_name = resolve_coarse_display_name(latitude, longitude)
    profile = _select_profile(display_name)
    now_utc = datetime.now(timezone.utc)
    return AirSummary(
        location=LocationInfo(
            latitude=round(latitude, 4),
            longitude=round(longitude, 4),
            display_name=display_name,
        ),
        record_type="demo",
        source=_demo_source(),
        retrieved_at=now_utc,
        valid_time=_DEMO_SAMPLE_BASE_UTC,
        pollutants=_build_pollutants(profile, _DEMO_SAMPLE_BASE_UTC, factor=1.0),
        quality_status="demo",
        limitations=_demo_limitations(fallback_reason),
    )


def build_demo_forecast(
    latitude: float,
    longitude: float,
    *,
    hours: int = 24,
    fallback_reason: str | None = None,
) -> ForecastResponse:
    """Return a deterministic, explicitly labelled demo ForecastResponse."""
    display_name = resolve_coarse_display_name(latitude, longitude)
    profile = _select_profile(display_name)
    now_utc = datetime.now(timezone.utc)

    # 3-hourly steps covering the requested forecast horizon
    step_count = max(1, math.ceil(hours / 3))
    points: list[ForecastPoint] = []
    for idx in range(step_count):
        vt = _DEMO_SAMPLE_BASE_UTC + timedelta(hours=idx * 3)
        # Mild deterministic diurnal wave for demo visualization
        wave = 1.0 + 0.12 * math.sin(idx * 0.8)
        points.append(
            ForecastPoint(
                valid_time=vt,
                pollutants=_build_pollutants(profile, vt, factor=wave),
            )
        )

    return ForecastResponse(
        record_type="demo",
        source=_demo_source(),
        retrieved_at=now_utc,
        quality_status="demo",
        points=points,
        limitations=_demo_limitations(fallback_reason),
    )
