"""Tests for health, source-status, and strict parity with contracts/openapi.yaml."""
from __future__ import annotations

from pathlib import Path

import httpx
import yaml
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_test_settings


def test_health_endpoint(demo_app) -> None:
    with TestClient(demo_app) as client:
        resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID")
    data = resp.json()
    assert data == {
        "status": "ok",
        "api_version": "1.0.0",
        "liveness": "healthy",
        "readiness": "degraded",
        "dependencies": {
            "database": {
                "status": "not_configured",
                "note": "Persistent account storage is not configured; guest operation remains available.",
            },
            "authentication": {
                "status": "not_configured",
                "note": "Managed authentication is not configured; protected account features are unavailable.",
            },
            "providers": {
                "status": "not_configured",
                "note": "No environmental provider is configured for this process.",
            },
        },
    }
    # Dependency states are intentionally sanitized: no topology, hosts, or secrets.
    serialized = resp.text.lower()
    assert "api_key" not in serialized
    assert "service_role" not in serialized


def test_source_status_endpoint_sanitized(demo_app) -> None:
    with TestClient(demo_app) as client:
        resp = client.get("/api/v1/source-status")

    assert resp.status_code == 200
    data = resp.json()
    providers = {item["provider"]: item for item in data["sources"]}
    assert {"open_meteo_cams", "cpcb_ogd", "openaq_v3", "imd_weather", "demo_fixture"}.issubset(providers)
    assert providers["cpcb_ogd"]["status"] == "disabled"
    assert providers["openaq_v3"]["status"] == "disabled"
    assert providers["imd_weather"]["status"] == "disabled"
    assert providers["demo_fixture"]["status"] == "demo"
    serialized = resp.text.lower()
    assert "api_key" not in serialized
    assert "service_role" not in serialized


def test_configured_ground_provider_distinguishes_missing_key_from_empty_query() -> None:
    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=False,
        airwise_enable_live_cpcb=True,
        airwise_enable_openaq=True,
        openaq_api_key="test-airwise-openaq",
    )
    app = create_app(
        settings,
        http_transport=httpx.MockTransport(lambda _request: httpx.Response(200, json={"results": []})),
    )
    with TestClient(app) as client:
        before = {source["provider"]: source for source in client.get("/api/v1/source-status").json()["sources"]}
        assert (before["cpcb_ogd"]["configuration"], before["cpcb_ogd"]["authentication"]) == ("missing", "missing")
        assert (before["openaq_v3"]["status"], before["openaq_v3"]["authentication"]) == ("loading", "unverified")

        stations = client.get(
            "/api/v1/map/stations",
            params={"bbox": "76.8,28.3,77.6,29.0", "zoom": 10, "provider": "openaq_v3"},
        )
        assert stations.status_code == 200
        assert stations.json()["stations"] == []

        checked = client.get("/api/v1/source-status")
        openaq = next(source for source in checked.json()["sources"] if source["provider"] == "openaq_v3")
        assert (openaq["status"], openaq["authentication"], openaq["outcome"]) == ("available", "verified", "empty")
        assert openaq["last_success_at"]
        assert "test-airwise-openaq" not in checked.text


def test_health_readiness_requires_fresh_daily_summary_source() -> None:
    """A map provider alone cannot make Today/Trends appear ready."""
    openaq_locations = {
        "results": [
            {
                "id": 555,
                "name": "Verified monitor",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.5975, "longitude": 77.1879},
                "provider": {"name": "OpenAQ partner"},
                "isMonitor": True,
                "datetimeLast": {"utc": "2026-11-29T20:00:00Z"},
                "sensors": [],
            }
        ]
    }
    app = create_app(
        make_test_settings(
            app_env="production",
            airwise_data_mode="live",
            airwise_enable_cams_forecast=False,
            airwise_enable_openaq=True,
            openaq_api_key="test-openaq-key",
        ),
        http_transport=httpx.MockTransport(lambda _request: httpx.Response(200, json=openaq_locations)),
    )

    with TestClient(app) as client:
        map_response = client.get(
            "/api/v1/map/stations",
            params={"bbox": "76.8,28.3,77.6,29.0", "zoom": 10},
        )
        health_response = client.get("/api/v1/health")
        summary_response = client.get("/api/v1/air/summary", params={"latitude": 28.61, "longitude": 77.20})

    assert map_response.status_code == 200
    assert health_response.status_code == 200
    health = health_response.json()
    assert health["dependencies"]["providers"]["status"] == "healthy"
    assert health["readiness"] == "degraded"
    assert summary_response.status_code == 503
    assert summary_response.json()["error"]["code"] == "SOURCE_UNAVAILABLE"


def test_openapi_contract_parity(demo_app) -> None:
    contract_path = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))

    expected_ops: set[tuple[str, str]] = set()
    for path, methods in contract["paths"].items():
        for method in methods:
            expected_ops.add((path, method.lower()))

    actual_schema = demo_app.openapi()
    actual_ops: set[tuple[str, str]] = set()
    for path, methods in actual_schema["paths"].items():
        for method in methods:
            actual_ops.add((path, method.lower()))

    assert actual_ops == expected_ops

    # These response and input schemas are hand-carried in the public contract.
    # Keep their complete structure (including sanitized-state descriptions) in
    # lockstep with the runtime-generated schema, not just their endpoints.
    for schema_name in (
        "HealthDependency",
        "HealthDependencies",
        "HealthResponse",
        "SourceStatusItem",
        "SourceStatusResponse",
        "ForecastResponse",
        "PlanRequest",
    ):
        assert (
            actual_schema["components"]["schemas"][schema_name]
            == contract["components"]["schemas"][schema_name]
        )
