"""Integration tests for AIRWISE v7 geospatial map endpoints, current multi-source air, and grounded explainer."""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.data_gov_cpcb import CpcbStationRecord
from app.adapters.places_geocoder import PlacesGeocoderAdapter
from app.errors import APIError
from app.main import create_app
from app.services.air_service import cpcb_record_to_map_station
from tests.conftest import make_open_meteo_payload, make_test_settings

CURRENT_OPENAQ_TIMESTAMP = datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _make_full_v7_transport(
    *,
    cams_pm25: float = 74.0,
    station_pm25: float = 98.5,
) -> httpx.MockTransport:
    cams = make_open_meteo_payload(hours=24, pm25_value=cams_pm25, pm10_value=122.0)
    cpcb_records = {
        "records": [
            {
                "station": f"Delhi Station {i}",
                "city": "Delhi",
                "state": "Delhi",
                "latitude": str(28.50 + i * 0.03),
                "longitude": str(77.10 + i * 0.03),
                "pollutant_id": "PM2.5",
                "pollutant_avg": str(92.0 + i),
                "last_update": "30-11-2026 02:00:00",
                "aqi": str(210 + i),
            }
            for i in range(15)
        ]
    }
    openaq_locs = {
        "results": [
            {
                "id": 555,
                "name": "US Embassy New Delhi",
                "locality": "Chanakyapuri",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.5975, "longitude": 77.1879},
                "provider": {"name": "AirNow"},
                "isMonitor": True,
                "datetimeLast": {"utc": CURRENT_OPENAQ_TIMESTAMP},
                "sensors": [{"id": 777, "parameter": {"name": "pm25", "units": "µg/m³"}}],
            }
        ]
    }
    weather = {
        "latitude": 28.625,
        "longitude": 77.25,
        "hourly": {
            "time": ["2026-11-29T20:00", "2026-11-29T21:00"],
            "temperature_2m": [16.5, 16.0],
            "relative_humidity_2m": [72, 74],
            "precipitation": [0.0, 0.0],
            "wind_speed_10m": [5.8, 5.1],
            "wind_direction_10m": [280, 285],
        },
    }
    firms = (
        "latitude,longitude,acq_date,acq_time,satellite,instrument,confidence,frp,daynight\n"
        "28.812,77.310,2026-11-29,0815,N,VIIRS,high,11.2,D\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        path = request.url.path
        if "air-quality-api.open-meteo.com" in host:
            return httpx.Response(200, json=cams)
        if "api.open-meteo.com" in host:
            return httpx.Response(200, json=weather)
        if "api.data.gov.in" in host:
            return httpx.Response(200, json=cpcb_records)
        if "api.openaq.org" in host:
            if path == "/v3/locations":
                return httpx.Response(200, json=openaq_locs)
            if path == "/v3/locations/555":
                return httpx.Response(200, json=openaq_locs)
            if path == "/v3/locations/555/latest":
                return httpx.Response(200, json={"results": [{"sensorsId": 777, "value": station_pm25, "datetime": {"utc": CURRENT_OPENAQ_TIMESTAMP}}]})
            if path == "/v3/sensors/777/hours":
                return httpx.Response(200, json={"results": [{"value": station_pm25, "parameter": {"name": "pm25", "units": "µg/m³"}, "period": {"datetimeTo": {"utc": CURRENT_OPENAQ_TIMESTAMP}}}]})
        if "firms.modaps.eosdis.nasa.gov" in host:
            return httpx.Response(200, text=firms)
        return httpx.Response(404, json={"error": "unmocked"})

    return httpx.MockTransport(handler)


def test_map_config_stations_clustering_context_and_coverage() -> None:
    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=True,
        airwise_enable_open_meteo_weather=True,
        airwise_enable_live_cpcb=True,
        data_gov_in_api_key="test-ogd",
        data_gov_in_resource_id="res-ogd",
        airwise_enable_openaq=True,
        openaq_api_key="test-oaq",
        airwise_enable_firms_fire=True,
        nasa_firms_map_key="test-firms",
        geocoder_provider="local_index",
    )
    app = create_app(settings, http_transport=_make_full_v7_transport())

    with TestClient(app) as client:
        # 1. Map config & layer descriptors
        cfg_resp = client.get("/api/v1/map/config")
        assert cfg_resp.status_code == 200
        cfg = cfg_resp.json()
        layer_ids = {l["layer_id"] for l in cfg["layers"]}
        assert {"ground_stations", "reported_official_aqi", "forecast_grid", "weather_context", "fire_hotspots", "admin_boundaries"}.issubset(layer_ids)

        # 2. Invalid bbox & giant bbox rejected with 422
        assert client.get("/api/v1/map/stations", params={"bbox": "78,28,77,29"}).status_code == 422
        assert client.get("/api/v1/map/stations", params={"bbox": "-100,-50,100,50"}).status_code == 422

        # 3. Zoomed-out stations -> clustered server-side when >12 stations
        clustered_resp = client.get("/api/v1/map/stations", params={"bbox": "76.8,28.3,77.6,29.0", "zoom": 6})
        assert clustered_resp.status_code == 200
        clustered = clustered_resp.json()
        assert clustered["clustered"] is True
        assert sum(c["station_count"] for c in clustered["clusters"]) == 16

        # 4. Zoomed-in stations -> individual station markers
        detailed_resp = client.get("/api/v1/map/stations", params={"bbox": "76.8,28.3,77.6,29.0", "zoom": 11})
        assert detailed_resp.status_code == 200
        detailed = detailed_resp.json()
        assert detailed["clustered"] is False
        assert len(detailed["stations"]) == 16
        mapped_openaq = next(item for item in detailed["stations"] if item["provider"] == "openaq_v3")
        assert mapped_openaq["pollutants"][0]["value"] == 98.5
        assert mapped_openaq["pollutants"][0]["valid_time"] == CURRENT_OPENAQ_TIMESTAMP

        # 5. Station detail & time series for OpenAQ
        st_detail = client.get("/api/v1/stations/openaq:555")
        assert st_detail.status_code == 200
        assert st_detail.json()["station"]["provider"] == "openaq_v3"
        st_obs = client.get("/api/v1/stations/openaq:555/observations")
        assert st_obs.status_code == 200
        assert st_obs.json()["points"][0]["value"] == 98.5

        # 6. Current multi-source endpoint separates ground observations vs model forecast vs weather
        curr = client.get("/api/v1/air-quality/current", params={"latitude": 28.6139, "longitude": 77.2090})
        assert curr.status_code == 200
        curr_data = curr.json()
        assert len(curr_data["ground_observations"]) >= 1
        openaq_reading = next(item for item in curr_data["ground_observations"] if item["provider"] == "openaq_v3")
        assert openaq_reading["pollutants"][0]["value"] == 98.5
        assert curr_data["model_forecast_context"]["record_type"] == "forecast"
        assert curr_data["weather_context"]["wind_speed_10m_kmh"] in (5.8, 5.1)

        # 7. Map context + fires + coverage + places search/reverse
        ctx = client.get("/api/v1/map/context", params={"bbox": "76.8,28.3,77.6,29.0", "include_weather": "true", "include_fires": "true"})
        assert ctx.status_code == 200
        assert len(ctx.json()["fires"]["hotspots"]) == 1
        assert "causality" in ctx.json()["fires"]["advisory_note"].lower()

        cov = client.get("/api/v1/coverage", params={"latitude": 28.6139, "longitude": 77.2090})
        assert cov.status_code == 200
        assert cov.json()["has_official_cpcb"] is True
        assert cov.json()["has_openaq"] is True

        places = client.get("/api/v1/places/search", params={"q": "Kochi"})
        assert places.status_code == 200
        assert places.json()["results"][0]["short_name"] == "Kochi"
        assert "OpenStreetMap" in places.json()["attribution"]


def test_summary_uses_nearest_verified_observation_when_cams_is_disabled() -> None:
    """A working ground monitor is useful, but never misrepresented as a forecast."""
    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=False,
        airwise_enable_openaq=True,
        openaq_api_key="test-oaq",
        geocoder_provider="local_index",
    )
    app = create_app(settings, http_transport=_make_full_v7_transport())

    with TestClient(app) as client:
        summary = client.get("/api/v1/air/summary", params={"latitude": 28.6139, "longitude": 77.2090})
        forecast = client.get("/api/v1/air/forecast", params={"latitude": 28.6139, "longitude": 77.2090})

    assert summary.status_code == 200
    body = summary.json()
    assert body["record_type"] == "observation"
    assert body["source"]["provider"] == "openaq_v3"
    assert body["source"]["data_kind"] == "station_observation"
    assert body["pollutants"][0]["value"] == 98.5
    assert any("Modelled forecast unavailable" in item for item in body["limitations"])
    # No observation is converted into a synthetic time-series forecast.
    assert forecast.status_code == 503


def test_fresh_station_observation_takes_precedence_over_lower_cams_forecast() -> None:
    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=True,
        airwise_enable_openaq=True,
        openaq_api_key="test-oaq",
        geocoder_provider="local_index",
    )
    app = create_app(
        settings,
        http_transport=_make_full_v7_transport(cams_pm25=47.5, station_pm25=107.6),
    )

    with TestClient(app) as client:
        summary_response = client.get(
            "/api/v1/air/summary",
            params={"latitude": 28.6139, "longitude": 77.2090},
        )
        summary = summary_response.json()
        forecast_response = client.get(
            "/api/v1/air/forecast",
            params={"latitude": 28.6139, "longitude": 77.2090, "hours": 6},
        )
        plan_response = client.post(
            "/api/v1/plan",
            json={
                "persona": "resident",
                "budget_preference": "no_cost",
                "routine": ["exercise"],
                "air_record_type": summary["record_type"],
                "quality_status": summary["quality_status"],
                "source_name": summary["source"]["source_name"],
                "pollutants": summary["pollutants"],
            },
        )

    assert summary_response.status_code == 200
    assert summary["record_type"] == "observation"
    assert summary["source"]["provider"] == "openaq_v3"
    assert summary["source"]["data_kind"] == "station_observation"
    assert summary["pollutants"][0]["value"] == 107.6
    assert any("CAMS" in item and "47.5" in item and "107.6" in item for item in summary["limitations"])
    assert any("not directly comparable" in item.lower() for item in summary["limitations"])
    conflict = next(item for item in summary["limitations"] if "Source conflict" in item)
    assert "latest_reported" in conflict
    assert "1h_model_step" in conflict
    assert "station-specific" in " ".join(summary["limitations"])

    assert forecast_response.status_code == 200
    forecast_pm25 = next(item for item in forecast_response.json()["points"][0]["pollutants"] if item["pollutant"] == "pm2_5")
    assert forecast_pm25["value"] == 47.5

    assert plan_response.status_code == 200
    exercise_action = next(
        action
        for action in plan_response.json()["actions"]
        if action["id"] == "ACT_OUTDOOR_EXERCISE_MODIFICATION"
    )
    assert exercise_action["priority"] == "high"
    assert "107.6" in exercise_action["relevant_pollutant_or_condition"]


def test_summary_does_not_wait_for_slow_cpcb_when_openaq_has_a_reading() -> None:
    """A slow official-feed page must not delay an independently verified monitor."""
    observed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    openaq_location = {
        "id": 555,
        "name": "Prompt OpenAQ station",
        "locality": "New Delhi",
        "country": {"code": "IN"},
        "coordinates": {"latitude": 28.5975, "longitude": 77.1879},
        "provider": {"name": "AirNow"},
        "isMonitor": True,
        "datetimeLast": {"utc": observed_at},
        "sensors": [{"id": 777, "parameter": {"name": "pm25", "units": "µg/m3"}}],
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        if "api.data.gov.in" in request.url.host:
            # This should be cancelled once the OpenAQ task supplies a real value.
            await asyncio.sleep(5)
            return httpx.Response(200, json={"records": []})
        if "api.openaq.org" in request.url.host:
            if request.url.path == "/v3/locations":
                return httpx.Response(200, json={"results": [openaq_location]})
            if request.url.path == "/v3/locations/555":
                return httpx.Response(200, json={"results": [openaq_location]})
            if request.url.path == "/v3/locations/555/latest":
                return httpx.Response(
                    200,
                    json={"results": [{"sensorsId": 777, "value": 98.5, "datetime": {"utc": observed_at}}]},
                )
        return httpx.Response(404, json={"error": "unmocked"})

    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=False,
        airwise_enable_live_cpcb=True,
        data_gov_in_api_key="test-ogd",
        data_gov_in_resource_id="res-ogd",
        airwise_enable_openaq=True,
        openaq_api_key="test-oaq",
        geocoder_provider="local_index",
    )
    app = create_app(settings, http_transport=httpx.MockTransport(handler))

    started = time.monotonic()
    with TestClient(app) as client:
        response = client.get("/api/v1/air/summary", params={"latitude": 28.6139, "longitude": 77.2090})
    elapsed = time.monotonic() - started

    assert response.status_code == 200
    assert response.json()["source"]["provider"] == "openaq_v3"
    assert elapsed < 1.5


def test_stale_openaq_sensor_is_excluded_from_current_but_labeled_on_map() -> None:
    fresh_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    openaq_location = {
        "id": 501,
        "name": "Mixed freshness monitor",
        "locality": "Ahmedabad",
        "country": {"code": "IN"},
        "coordinates": {"latitude": 23.03457, "longitude": 72.53288},
        "provider": {"name": "IIMA Ventures"},
        "isMonitor": True,
        "datetimeLast": {"utc": fresh_at},
        "sensors": [
            {"id": 5011, "parameter": {"name": "pm25", "units": "µg/m³"}},
            {"id": 5010, "parameter": {"name": "pm10", "units": "µg/m³"}},
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "air-quality-api.open-meteo.com":
            return httpx.Response(200, json=make_open_meteo_payload(hours=24, pm25_value=21.0))
        if request.url.host == "api.openaq.org":
            if request.url.path in {"/v3/locations", "/v3/locations/501"}:
                return httpx.Response(200, json={"results": [openaq_location]})
            if request.url.path == "/v3/locations/501/latest":
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {"sensorsId": 5011, "value": 24.5, "datetime": {"utc": fresh_at}},
                            {"sensorsId": 5010, "value": 180.0, "datetime": {"utc": "2022-06-01T12:00:00Z"}},
                        ]
                    },
                )
        return httpx.Response(404, json={"error": "unmocked"})

    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=True,
        airwise_enable_openaq=True,
        openaq_api_key="test-oaq",
        geocoder_provider="local_index",
    )
    app = create_app(settings, http_transport=httpx.MockTransport(handler))

    with TestClient(app) as client:
        current = client.get(
            "/api/v1/air-quality/current",
            params={"latitude": 23.03457, "longitude": 72.53288},
        )
        summary = client.get(
            "/api/v1/air/summary",
            params={"latitude": 23.03457, "longitude": 72.53288},
        )
        mapped = client.get(
            "/api/v1/map/stations",
            params={"bbox": "72.4,22.9,72.7,23.2", "zoom": 11, "provider": "openaq_v3"},
        )

    assert current.status_code == 200
    assert summary.status_code == 200
    assert summary.json()["record_type"] == "observation"
    assert summary.json()["pollutants"][0]["value"] == 24.5
    assert all(p["value"] != 180.0 for p in summary.json()["pollutants"])
    current_station = current.json()["ground_observations"][0]
    assert current_station["pollutants"] == [
        {
            "pollutant": "pm2_5",
            "value": 24.5,
            "unit": "µg/m³",
            "averaging_period": "latest_reported",
            "valid_time": fresh_at,
            "quality_note": None,
        }
    ]
    assert any("stale or untimed pollutant reading" in item for item in current.json()["limitations"])

    assert mapped.status_code == 200
    map_station = mapped.json()["stations"][0]
    pm10 = next(item for item in map_station["pollutants"] if item["pollutant"] == "pm10")
    assert pm10["value"] == 180.0
    assert pm10["valid_time"] == "2022-06-01T12:00:00Z"
    assert "reading_stale" in pm10["quality_note"]


def test_map_stations_returns_verified_openaq_partial_result_when_cpcb_exceeds_deadline() -> None:
    openaq_location = {
        "id": 555,
        "name": "Verified Delhi monitor",
        "country": {"code": "IN"},
        "coordinates": {"latitude": 28.5975, "longitude": 77.1879},
        "datetimeLast": {"utc": CURRENT_OPENAQ_TIMESTAMP},
        "sensors": [{"id": 777, "parameter": {"name": "pm25", "units": "µg/m³"}}],
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.data.gov.in":
            await asyncio.sleep(5)
            return httpx.Response(200, json={"records": []})
        if request.url.host == "api.openaq.org" and request.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": [openaq_location]})
        if request.url.host == "api.openaq.org" and request.url.path == "/v3/locations/555/latest":
            return httpx.Response(
                200,
                json={"results": [{"sensorsId": 777, "value": 42.3, "datetime": {"utc": CURRENT_OPENAQ_TIMESTAMP}}]},
            )
        return httpx.Response(404, json={"results": []})

    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=False,
        airwise_enable_live_cpcb=True,
        data_gov_in_api_key="test-ogd",
        data_gov_in_resource_id="test-resource",
        airwise_enable_openaq=True,
        openaq_api_key="test-oaq",
        upstream_timeout_seconds=0.2,
        geocoder_provider="local_index",
    )
    app = create_app(settings, http_transport=httpx.MockTransport(handler))

    started = time.monotonic()
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/map/stations",
            params={"bbox": "76.8,28.3,77.6,29.0", "zoom": 11, "provider": "all"},
        )
    elapsed = time.monotonic() - started

    assert response.status_code == 200
    body = response.json()
    assert body["sources_queried"] == ["openaq_v3"]
    assert len(body["stations"]) == 1
    assert body["stations"][0]["pollutants"][0]["value"] == 42.3
    assert any("cpcb_ogd station query did not finish" in note for note in body["limitations"])
    assert elapsed < 3.5


def test_assistant_explain_rejects_hallucinated_concentration_numbers() -> None:
    # OpenAI invents 444.4 µg/m³ when CAMS forecast shows PM2.5 74.0 µg/m³ -> rejected & safe deterministic fallback returned
    cams = make_open_meteo_payload(hours=24, pm25_value=74.0)

    def handler(request: httpx.Request) -> httpx.Response:
        if "air-quality-api.open-meteo.com" in request.url.host:
            return httpx.Response(200, json=cams)
        if "api.openai.com" in request.url.host:
            return httpx.Response(
                200,
                json={
                    "status": "completed",
                    "output_text": json.dumps(
                        {
                            "answer": "Measured PM2.5 is 444.4 µg/m³ right now outside.",
                            "evidence_ids": ["E001"],
                            "limitations": ["Hallucinated number test"],
                        }
                    ),
                },
            )
        return httpx.Response(404)

    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=True,
        openai_chat_enabled=True,
        openai_api_key="sk-test-1234567890",
        openai_model="gpt-4o-mini",
    )
    app = create_app(settings, http_transport=httpx.MockTransport(handler))
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/assistant/explain",
            json={"question": "What does PM2.5 look like today?", "latitude": 28.61, "longitude": 77.20},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_enabled"] is False
    assert body["fallback_reason"] == "ai_ungrounded_claim"
    assert "444.4" not in body["answer"]


def test_map_forecast_layer_requires_confirmed_open_meteo_terms() -> None:
    settings = make_test_settings(
        app_env="production",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=True,
        airwise_open_meteo_non_commercial_confirmed=False,
        geocoder_provider="local_index",
    )
    app = create_app(settings, http_transport=httpx.MockTransport(lambda _request: httpx.Response(404)))

    with TestClient(app) as client:
        response = client.get("/api/v1/map/config")

    assert response.status_code == 200
    forecast = next(layer for layer in response.json()["layers"] if layer["layer_id"] == "forecast_grid")
    assert forecast["available"] is False


def test_nominatim_search_sends_only_structured_coarse_city_query() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json=[
                {
                    "lat": "25.5941",
                    "lon": "85.1376",
                    "display_name": "Patna, Bihar, India",
                    "address": {"city": "Patna", "state": "Bihar", "country_code": "in"},
                }
            ],
        )

    adapter = PlacesGeocoderAdapter(
        provider="nominatim",
        user_agent="AIRWISE/1.0 (https://airwise-web.onrender.com)",
        http_transport=httpx.MockTransport(handler),
    )
    places = asyncio.run(adapter.search_places("Patna, Bihar"))

    assert len(places) == 1
    assert places[0].provider == "nominatim"
    assert len(requests) == 1
    params = requests[0].url.params
    assert params["city"] == "Patna"
    assert params["state"] == "Bihar"
    assert params["countrycodes"] == "in"
    assert params["featureType"] == "city"
    assert "q" not in params
    assert "AIRWISE" in requests[0].headers["User-Agent"]

    with pytest.raises(APIError, match="street-level addresses"):
        asyncio.run(adapter.search_places("12 Main Road, Patna"))


def test_reverse_geocode_coarsens_coordinates_and_validates_wgs84() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "lat": "28.61",
                "lon": "77.21",
                "display_name": "New Delhi, Delhi, India",
                "address": {"city": "New Delhi", "state": "Delhi", "country_code": "in"},
            },
        )

    adapter = PlacesGeocoderAdapter(
        provider="nominatim",
        http_transport=httpx.MockTransport(handler),
    )
    place = asyncio.run(adapter.reverse_geocode(latitude=28.6139, longitude=77.2094))

    assert place.provider == "nominatim"
    assert len(requests) == 1
    assert requests[0].url.params["lat"] == "28.61"
    assert requests[0].url.params["lon"] == "77.21"
    with pytest.raises(APIError, match="finite WGS84"):
        asyncio.run(adapter.reverse_geocode(latitude=float("nan"), longitude=77.2))


def test_cpcb_station_without_coordinates_cannot_become_a_zero_zero_map_marker() -> None:
    station = CpcbStationRecord(
        station_id="missing-coordinates",
        station_name="Unlocated station",
        city=None,
        state=None,
        country="IN",
        latitude=None,
        longitude=None,
        agency="CPCB",
        source_kind="ground_observation",
        provider="cpcb_ogd",
        source_url="https://data.gov.in",
        observed_at=None,
        freshness="unknown",
    )

    with pytest.raises(ValueError, match="without verified coordinates"):
        cpcb_record_to_map_station(station)
