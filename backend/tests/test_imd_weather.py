"""IMD API authentication, current-weather parsing, and explicit fallback tests."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_test_settings


def _imd_station() -> dict[str, str]:
    observed_at = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    return {
        "ID": "B48970CA",
        "STATION": "LODI ROAD",
        "DATE": observed_at.strftime("%Y-%m-%d"),
        "TIME": observed_at.strftime("%H:%M"),
        "Latitude": "28.5885",
        "Longitude": "77.2224",
        "CURR_TEMP": "24.5",
        "RH": "52",
        "WIND_SPEED": "8",
        "WIND_DIRECTION": "189",
        "LAST_24_HRS_RAINFALL": "0.0",
    }


def _open_meteo_weather_payload() -> dict[str, object]:
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    return {
        "latitude": 28.625,
        "longitude": 77.25,
        "hourly": {
            "time": [now.strftime("%Y-%m-%dT%H:%M")],
            "temperature_2m": [21.0],
            "relative_humidity_2m": [45],
            "precipitation": [0.0],
            "wind_speed_10m": [4.0],
            "wind_direction_10m": [240],
        },
    }


def test_imd_current_weather_uses_jwt_and_reports_station_provenance() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/oauth/token.php":
            assert json.loads(request.content) == {
                "email": "imd-user@example.test",
                "password": "test-imd-password",
            }
            return httpx.Response(200, json={"access_token": "test-imd-jwt", "expires_in": 3600})
        if request.url.path == "/api/v1/current_wx":
            assert request.headers["X-API-KEY"] == "test-imd-api-key"
            assert request.headers["Authorization"] == "Bearer test-imd-jwt"
            return httpx.Response(200, json={"data": [_imd_station()]})
        return httpx.Response(404)

    app = create_app(
        make_test_settings(
            airwise_enable_imd_weather=True,
            imd_api_key="test-imd-api-key",
            imd_api_email="imd-user@example.test",
            imd_api_password="test-imd-password",
        ),
        http_transport=httpx.MockTransport(handler),
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/context/weather",
            params={"latitude": 28.6139, "longitude": 77.2090},
        )
        status = client.get("/api/v1/source-status")

    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "imd_weather"
    assert data["location"]["display_name"] == "LODI ROAD"
    assert data["current"]["temperature_2m_c"] == 24.5
    assert data["current"]["relative_humidity_2m_pct"] == 52.0
    assert data["current"]["wind_speed_10m_kmh"] == 8.0
    assert data["hourly"] == []
    assert any("weather station" in note.lower() for note in data["limitations"])
    imd_status = next(item for item in status.json()["sources"] if item["provider"] == "imd_weather")
    assert (imd_status["status"], imd_status["configuration"], imd_status["authentication"]) == (
        "available",
        "configured",
        "verified",
    )
    assert "test-imd-api-key" not in response.text + status.text
    assert "test-imd-jwt" not in response.text + status.text
    assert "test-imd-password" not in response.text + status.text
    assert len(requests) == 2


def test_expired_imd_jwt_is_refreshed_once_before_fallback() -> None:
    token_requests = 0
    weather_requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_requests, weather_requests
        if request.url.path == "/api/oauth/token.php":
            token_requests += 1
            return httpx.Response(
                200,
                json={"access_token": f"test-imd-jwt-{token_requests}", "expires_in": 3600},
            )
        if request.url.path == "/api/v1/current_wx":
            weather_requests += 1
            if request.headers["Authorization"] == "Bearer test-imd-jwt-1":
                return httpx.Response(401)
            return httpx.Response(200, json=[_imd_station()])
        return httpx.Response(404)

    app = create_app(
        make_test_settings(
            airwise_enable_imd_weather=True,
            imd_api_key="test-imd-api-key",
            imd_api_email="imd-user@example.test",
            imd_api_password="test-imd-password",
        ),
        http_transport=httpx.MockTransport(handler),
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/context/weather",
            params={"latitude": 28.6139, "longitude": 77.2090},
        )

    assert response.status_code == 200
    assert response.json()["provider"] == "imd_weather"
    assert token_requests == 2
    assert weather_requests == 2


def test_missing_imd_credentials_are_reported_and_open_meteo_fallback_is_labelled() -> None:
    settings = make_test_settings(
        airwise_enable_imd_weather=True,
        airwise_enable_open_meteo_weather=True,
        airwise_open_meteo_non_commercial_confirmed=True,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.open-meteo.com":
            return httpx.Response(200, json=_open_meteo_weather_payload())
        raise AssertionError(f"Unexpected upstream request: {request.url.host}")

    app = create_app(settings, http_transport=httpx.MockTransport(handler))

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/context/weather",
            params={"latitude": 28.6139, "longitude": 77.2090},
        )
        status = client.get("/api/v1/source-status")

    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "open_meteo_weather"
    assert any("IMD weather is enabled" in note for note in data["limitations"])
    imd_status = next(item for item in status.json()["sources"] if item["provider"] == "imd_weather")
    assert (imd_status["status"], imd_status["configuration"], imd_status["authentication"]) == (
        "disabled",
        "missing",
        "missing",
    )
