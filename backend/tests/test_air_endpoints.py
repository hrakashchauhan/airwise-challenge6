"""Tests for air summary, forecast, provenance, quality checks, and failure fallbacks."""
from __future__ import annotations

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import json_transport, make_open_meteo_payload


def test_demo_mode_summary_and_forecast_labels(demo_app) -> None:
    with TestClient(demo_app) as client:
        summary_resp = client.get("/api/v1/air/summary", params={"latitude": 28.6139, "longitude": 77.2090})
        forecast_resp = client.get("/api/v1/air/forecast", params={"latitude": 28.6139, "longitude": 77.2090, "hours": 12})

    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["record_type"] == "demo"
    assert summary["quality_status"] == "demo"
    assert summary["source"]["data_kind"] == "demo_fixture"
    assert "DEMO — NOT LIVE DATA" in summary["source"]["source_name"]
    assert any("DEMO — NOT LIVE DATA" in lim for lim in summary["limitations"])
    assert summary["location"]["display_name"] == "Delhi, Delhi (approximate city centre)"
    assert summary["retrieved_at"].endswith("Z")
    assert summary["valid_time"].endswith("Z")

    assert forecast_resp.status_code == 200
    forecast = forecast_resp.json()
    assert forecast["record_type"] == "demo"
    assert forecast["source"]["data_kind"] == "demo_fixture"
    assert len(forecast["points"]) == 4  # 12 hours at 3-hour demo steps
    assert any("DEMO — NOT LIVE DATA" in lim for lim in forecast["limitations"])


def test_invalid_coordinates_and_hours_return_422(demo_app) -> None:
    with TestClient(demo_app) as client:
        for params in (
            {"latitude": 95.0, "longitude": 77.2},
            {"latitude": -91.0, "longitude": 77.2},
            {"latitude": 28.6, "longitude": 181.0},
            {"latitude": "not_a_number", "longitude": 77.2},
        ):
            r = client.get("/api/v1/air/summary", params=params)
            assert r.status_code == 422
            assert r.json()["error"]["code"] == "VALIDATION_ERROR"

        r_bad_hours_low = client.get("/api/v1/air/forecast", params={"latitude": 28.6, "longitude": 77.2, "hours": 2})
        r_bad_hours_high = client.get("/api/v1/air/forecast", params={"latitude": 28.6, "longitude": 77.2, "hours": 73})
        assert r_bad_hours_low.status_code == 422
        assert r_bad_hours_high.status_code == 422


def test_live_cams_adapter_preserves_forecast_provenance_and_never_claims_cpcb() -> None:
    payload = make_open_meteo_payload(hours=24, pm25_value=82.5)
    settings = Settings(
        app_env="test",
        airwise_data_mode="auto",
        airwise_enable_cams_forecast=True,
        upstream_retry_base_delay_seconds=0.0,
    )
    app = create_app(settings, http_transport=json_transport(200, payload))

    with TestClient(app) as client:
        summary_resp = client.get("/api/v1/air/summary", params={"latitude": 19.0760, "longitude": 72.8777})
        forecast_resp = client.get("/api/v1/air/forecast", params={"latitude": 19.0760, "longitude": 72.8777, "hours": 6})
        status_resp = client.get("/api/v1/source-status")

    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["record_type"] == "forecast"
    assert summary["quality_status"] == "valid"
    assert summary["source"]["provider"] == "open_meteo_cams"
    assert summary["source"]["data_kind"] == "model_forecast"
    assert summary["source"]["model_name"] == "CAMS Global"
    assert summary["source"]["grid_resolution_km"] == 45.0
    assert any("NOT a ground-station observation or official Indian CPCB AQI" in lim for lim in summary["limitations"])

    pm25 = next(p for p in summary["pollutants"] if p["pollutant"] == "pm2_5")
    assert pm25["value"] == 82.5
    assert pm25["unit"] == "μg/m³"

    assert forecast_resp.status_code == 200
    forecast = forecast_resp.json()
    assert forecast["record_type"] == "forecast"
    assert len(forecast["points"]) == 6

    cams_status = next(s for s in status_resp.json()["sources"] if s["provider"] == "open_meteo_cams")
    assert cams_status["status"] == "available"
    assert cams_status["last_success_at"] is not None


def test_missing_and_suspect_pollutants_never_convert_to_zero() -> None:
    payload = make_open_meteo_payload(hours=12, pm25_value=None, pm10_value=-15.0)
    settings = Settings(
        app_env="test",
        airwise_data_mode="auto",
        airwise_enable_cams_forecast=True,
        upstream_retry_base_delay_seconds=0.0,
    )
    app = create_app(settings, http_transport=json_transport(200, payload))

    with TestClient(app) as client:
        resp = client.get("/api/v1/air/summary", params={"latitude": 12.9716, "longitude": 77.5946})

    assert resp.status_code == 200
    data = resp.json()
    assert data["quality_status"] == "suspect"
    pm25 = next(p for p in data["pollutants"] if p["pollutant"] == "pm2_5")
    pm10 = next(p for p in data["pollutants"] if p["pollutant"] == "pm10")
    assert pm25["value"] is None
    assert pm10["value"] is None
    assert "invalid" in pm10["quality_note"].lower()

    # Partial-only test (null without negative)
    partial_payload = make_open_meteo_payload(hours=12, pm25_value=None, pm10_value=50.0)
    partial_app = create_app(settings, http_transport=json_transport(200, partial_payload))
    with TestClient(partial_app) as client:
        partial_resp = client.get("/api/v1/air/summary", params={"latitude": 12.9716, "longitude": 77.5946})
    assert partial_resp.status_code == 200
    assert partial_resp.json()["quality_status"] == "partial"


def test_upstream_timeout_uses_stale_cache_or_demo_fallback_or_503() -> None:
    call_count = 0
    good_payload = make_open_meteo_payload(hours=12, pm25_value=61.0)

    def flaky_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return httpx.Response(200, json=good_payload)
        raise httpx.ReadTimeout("Simulated upstream timeout")

    # 1) Prime cache, expire fresh TTL (0s? min is 1, so inspect cache helper / force stale)
    settings_stale = Settings(
        app_env="test",
        airwise_data_mode="auto",
        airwise_enable_cams_forecast=True,
        upstream_max_retries=1,
        upstream_retry_base_delay_seconds=0.0,
        cache_fresh_ttl_seconds=1,
        cache_stale_ttl_seconds=3600,
    )
    app_stale = create_app(settings_stale, http_transport=httpx.MockTransport(flaky_handler))
    with TestClient(app_stale) as client:
        first = client.get("/api/v1/air/summary", params={"latitude": 9.9312, "longitude": 76.2673})
        assert first.status_code == 200
        assert first.json()["quality_status"] == "valid"

        # Backdate cache entry age by > fresh_ttl so next request triggers upstream and falls back to stale cache
        key = next(iter(app_stale.state.air_service._cache._entries.keys()))
        ds, cached_at = app_stale.state.air_service._cache._entries[key]
        from datetime import timedelta
        app_stale.state.air_service._cache._entries[key] = (ds, cached_at - timedelta(seconds=60))

        second = client.get("/api/v1/air/summary", params={"latitude": 9.9312, "longitude": 76.2673})
        assert second.status_code == 200
        stale_data = second.json()
        assert stale_data["quality_status"] == "stale"
        assert stale_data["record_type"] == "forecast"
        assert any("STALE CACHE WARNING" in lim for lim in stale_data["limitations"])

    # 2) Timeout with empty cache falls back cleanly to clearly labelled DEMO
    def always_timeout(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Simulated timeout")

    app_demo_fallback = create_app(
        Settings(
            app_env="test",
            airwise_data_mode="auto",
            airwise_enable_cams_forecast=True,
            airwise_demo_fallback_on_error=True,
            upstream_max_retries=1,
            upstream_retry_base_delay_seconds=0.0,
        ),
        http_transport=httpx.MockTransport(always_timeout),
    )
    with TestClient(app_demo_fallback) as client:
        fb = client.get("/api/v1/air/summary", params={"latitude": 25.5941, "longitude": 85.1376})
    assert fb.status_code == 200
    assert fb.json()["record_type"] == "demo"
    assert fb.json()["quality_status"] == "demo"

    # 3) Timeout with fallback disabled returns 503
    app_no_fallback = create_app(
        Settings(
            app_env="test",
            airwise_data_mode="live",
            airwise_enable_cams_forecast=True,
            airwise_demo_fallback_on_error=False,
            upstream_max_retries=1,
            upstream_retry_base_delay_seconds=0.0,
        ),
        http_transport=httpx.MockTransport(always_timeout),
    )
    with TestClient(app_no_fallback) as client:
        err = client.get("/api/v1/air/summary", params={"latitude": 25.5941, "longitude": 85.1376})
    assert err.status_code == 503
    assert err.json()["error"]["code"] == "SOURCE_UNAVAILABLE"


def test_malformed_upstream_response_handled_safely() -> None:
    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"{not-valid-json")

    app = create_app(
        Settings(
            app_env="test",
            airwise_data_mode="live",
            airwise_enable_cams_forecast=True,
            airwise_demo_fallback_on_error=False,
            upstream_max_retries=0,
            upstream_retry_base_delay_seconds=0.0,
        ),
        http_transport=httpx.MockTransport(bad_json_handler),
    )
    with TestClient(app) as client:
        resp = client.get("/api/v1/air/summary", params={"latitude": 28.6139, "longitude": 77.2090})
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "SOURCE_UNAVAILABLE"

    # Missing hourly schema
    app_schema = create_app(
        Settings(
            app_env="test",
            airwise_data_mode="live",
            airwise_enable_cams_forecast=True,
            airwise_demo_fallback_on_error=False,
            upstream_max_retries=0,
            upstream_retry_base_delay_seconds=0.0,
        ),
        http_transport=json_transport(200, {"unexpected": "shape"}),
    )
    with TestClient(app_schema) as client:
        resp2 = client.get("/api/v1/air/summary", params={"latitude": 28.6139, "longitude": 77.2090})
    assert resp2.status_code == 503
