"""Tests for health, source-status, and strict parity with contracts/openapi.yaml."""
from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient


def test_health_endpoint(demo_app) -> None:
    with TestClient(demo_app) as client:
        resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID")
    data = resp.json()
    assert data == {"status": "ok", "api_version": "1.0.0"}
    # Ensure no topology or secrets leak
    assert set(data.keys()) == {"status", "api_version"}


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
