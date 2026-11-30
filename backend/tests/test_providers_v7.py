"""Tests for AIRWISE v7 environmental adapters and strict NO_DEMO_POLICY enforcement."""
from __future__ import annotations

import asyncio
import json
import logging
import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.base import BoundedTTLCache
from app.adapters.data_gov_cpcb import CpcbOgdAdapter
from app.adapters.nasa_firms import NasaFirmsAdapter
from app.adapters.open_meteo_cams import OpenMeteoCamsAdapter, UpstreamAdapterError
from app.adapters.open_meteo_weather import OpenMeteoWeatherAdapter
from app.adapters.openaq_v3 import OpenAQv3Adapter
from app.adapters.places_geocoder import PlacesGeocoderAdapter
from app.errors import APIError
from app.main import create_app
from tests.conftest import make_test_settings


async def test_bounded_cache_coalesces_concurrent_loads_and_shields_shared_task() -> None:
    cache: BoundedTTLCache[int] = BoundedTTLCache()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def load() -> int:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return 7

    cancelled_waiter = asyncio.create_task(cache.run_coalesced("same-public-key", load))
    await started.wait()
    remaining_waiter = asyncio.create_task(cache.run_coalesced("same-public-key", load))
    await asyncio.sleep(0)
    cancelled_waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled_waiter
    release.set()

    assert await remaining_waiter == 7
    assert calls == 1


def test_production_never_allows_demo_mode_or_demo_source_status() -> None:
    prod_settings = make_test_settings(
        app_env="production",
        airwise_data_mode="demo",
        airwise_enable_cams_forecast=False,
        airwise_demo_fallback_on_error=True,
    )
    assert prod_settings.is_demo_allowed() is False
    assert prod_settings.is_test_error_fallback_allowed() is False

    app = create_app(prod_settings)
    with TestClient(app) as client:
        status_resp = client.get("/api/v1/source-status")
        assert status_resp.status_code == 200
        providers = {item["provider"]: item for item in status_resp.json()["sources"]}
        assert "demo_fixture" not in providers

        air_resp = client.get("/api/v1/air/summary", params={"latitude": 28.61, "longitude": 77.20})
        assert air_resp.status_code == 503
        assert air_resp.json()["error"]["code"] == "SOURCE_UNAVAILABLE"


async def test_cpcb_ogd_adapter_groups_rows_converts_ist_and_flags_anomalies() -> None:
    ogd_payload = {
        "records": [
            {
                "station": "ITO, Delhi - CPCB",
                "city": "Delhi",
                "state": "Delhi",
                "latitude": "28.6286",
                "longitude": "77.2410",
                "pollutant_id": "PM2.5",
                "pollutant_avg": "95",
                "pollutant_min": "40",
                "pollutant_max": "160",
                "last_update": "30-11-2026 02:30:00",
                "aqi": "217",
                "predominant_parameter": "PM2.5",
            },
            {
                "station": "ITO, Delhi - CPCB",
                "city": "Delhi",
                "state": "Delhi",
                "latitude": "28.6286",
                "longitude": "77.2410",
                "pollutant_id": "PM10",
                "pollutant_avg": "180",
                "last_update": "30-11-2026 02:30:00",
            },
            {
                "station": "ITO, Delhi - CPCB",
                "city": "Delhi",
                "state": "Delhi",
                "latitude": "28.6286",
                "longitude": "77.2410",
                "pollutant_id": "CO",
                "pollutant_avg": "-12",  # Negative sensor spike -> anomaly flagged
                "last_update": "30-11-2026 02:30:00",
            },
        ]
    }
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, json=ogd_payload))
    adapter = CpcbOgdAdapter(
        enabled=True,
        api_key="super-secret-ogd-key",
        resource_id="res-123",
        http_transport=transport,
    )
    stations, stale = await adapter.fetch_stations(bbox=(76.5, 28.0, 78.0, 29.0))
    assert not stale
    assert len(stations) == 1
    st = stations[0]
    assert st.source_kind == "ground_observation"
    assert st.reported_official_aqi == 217
    assert st.has_anomalies is True
    assert st.readings["pm2_5"].unit == "µg/m³"
    assert st.readings["co"].anomaly_flag is True
    assert st.observed_at is not None and st.observed_at.hour == 21  # 02:30 IST == 21:00 UTC prev day
    assert adapter.health().outcome == "data"
    assert adapter.health().authentication_rejected is False


async def test_cpcb_ogd_adapter_paginates_before_local_bbox_filtering() -> None:
    """A station catalogue must not be silently limited to offset zero."""
    offsets: list[int] = []
    row = {
        "station": "Paged Station, Delhi - CPCB",
        "city": "Delhi",
        "state": "Delhi",
        "latitude": "28.6286",
        "longitude": "77.2410",
        "pollutant_id": "PM2.5",
        "pollutant_avg": "95",
        "last_update": "30-11-2026 02:30:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params["offset"])
        offsets.append(offset)
        rows = [{**row} for _ in range(250)] if offset == 0 else [{**row}]
        return httpx.Response(200, json={"records": rows})

    adapter = CpcbOgdAdapter(
        enabled=True,
        api_key="test-key",
        resource_id="resource-id",
        http_transport=httpx.MockTransport(handler),
    )
    stations, stale = await adapter.fetch_stations(limit=100)

    assert stale is False
    assert offsets == [0, 250]
    assert len(stations) == 1
    assert stations[0].station_name.startswith("Paged Station")


async def test_cpcb_ogd_adapter_marks_bounded_raw_window_as_truncated() -> None:
    """Consumers must disclose when pagination stops at the protective raw-row cap."""
    offsets: list[int] = []
    row = {
        "station": "Capped Station, Delhi - CPCB",
        "city": "Delhi",
        "state": "Delhi",
        "latitude": "28.6286",
        "longitude": "77.2410",
        "pollutant_id": "PM2.5",
        "pollutant_avg": "95",
        "last_update": "30-11-2026 02:30:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        offsets.append(int(request.url.params["offset"]))
        return httpx.Response(200, json={"records": [{**row} for _ in range(250)]})

    adapter = CpcbOgdAdapter(
        enabled=True,
        api_key="test-key",
        resource_id="resource-id",
        http_transport=httpx.MockTransport(handler),
    )
    stations, stale = await adapter.fetch_stations(limit=1)

    assert stale is False
    assert len(stations) == 1
    assert offsets == [0, 250]
    assert adapter.last_fetch_was_truncated is True
    assert "coverage may be incomplete" in adapter.health().note
    assert adapter.health().outcome == "data"


async def test_cpcb_coalesces_identical_concurrent_catalog_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = CpcbOgdAdapter(enabled=True, api_key="configured-test-key", resource_id="test-resource")
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def fake_fetch_from_ogd(**_kwargs: object):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return [], False

    monkeypatch.setattr(adapter, "_fetch_from_ogd", fake_fetch_from_ogd)
    first = asyncio.create_task(adapter.fetch_stations(city="New Delhi", state="Delhi", limit=10))
    second = asyncio.create_task(adapter.fetch_stations(city="New Delhi", state="Delhi", limit=10))
    await started.wait()
    await asyncio.sleep(0)
    release.set()

    results = await asyncio.gather(first, second)
    assert calls == 1
    assert results == [([], False), ([], False)]
    assert adapter.health().outcome == "empty"


async def test_openaq_v3_adapter_fetches_locations_detail_and_hours() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("X-API-Key") == "openaq-test-key"
        path = request.url.path
        if path == "/v3/locations":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": 2178,
                            "name": "Pusa, Delhi",
                            "locality": "New Delhi",
                            "country": {"code": "IN"},
                            "coordinates": {"latitude": 28.6396, "longitude": 77.1462},
                            "provider": {"name": "CPCB"},
                            "owner": {"name": "Government of India"},
                            "isMonitor": True,
                            "isMobile": False,
                            "datetimeLast": {"utc": "2026-11-29T20:00:00Z"},
                            "sensors": [{"id": 9001, "parameter": {"name": "pm25", "units": "µg/m³"}}],
                        }
                    ]
                },
            )
        if path == "/v3/locations/2178":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": 2178,
                            "name": "Pusa, Delhi",
                            "locality": "New Delhi",
                            "country": {"code": "IN"},
                            "coordinates": {"latitude": 28.6396, "longitude": 77.1462},
                            "provider": {"name": "CPCB"},
                            "isMonitor": True,
                            "sensors": [{"id": 9001, "parameter": {"name": "pm25", "units": "µg/m³"}}],
                        }
                    ]
                },
            )
        if path == "/v3/locations/2178/latest":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"sensorsId": 9001, "value": 88.4, "datetime": {"utc": "2026-11-29T20:00:00Z"}}
                    ]
                },
            )
        if path == "/v3/sensors/9001/hours":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "value": 81.2,
                            "parameter": {"name": "pm25", "units": "µg/m³"},
                            "period": {"datetimeTo": {"utc": "2026-11-29T19:00:00Z"}},
                        },
                        {
                            "value": 88.4,
                            "parameter": {"name": "pm25", "units": "µg/m³"},
                            "period": {"datetimeTo": {"utc": "2026-11-29T20:00:00Z"}},
                        },
                    ]
                },
            )
        return httpx.Response(404, json={"results": []})

    adapter = OpenAQv3Adapter(enabled=True, api_key="openaq-test-key", http_transport=httpx.MockTransport(handler))
    locs, stale = await adapter.fetch_locations_in_bbox(bbox=(76.5, 28.0, 78.0, 29.0))
    assert not stale and len(locs) == 1
    detail = await adapter.fetch_location_detail(2178)
    assert detail.sensors["pm2_5"].value == 88.4
    assert detail.sensors["pm2_5"].observed_at is not None
    assert adapter.health().outcome == "data"
    series = await adapter.fetch_sensor_observations(9001, parameter="pm2_5", mode="hours")
    assert [pt.value for pt in series] == [81.2, 88.4]
    assert series[0].averaging_period == "1h"


async def test_openaq_near_query_uses_latitude_longitude_and_restores_truncation_from_cache() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.params["coordinates"] == "25.61,85.14"
        assert request.url.params["order_by"] == "id"
        assert request.url.params["sort_order"] == "desc"
        return httpx.Response(
            200,
            json={
                "meta": {"found": 2, "limit": 1, "page": 1},
                "results": [
                    {
                        "id": 8118,
                        "name": "Example monitor",
                        "country": {"code": "IN"},
                        "coordinates": {"latitude": 25.61, "longitude": 85.14},
                        "sensors": [],
                    }
                ],
            },
        )

    adapter = OpenAQv3Adapter(
        enabled=True,
        api_key="test-key",
        http_transport=httpx.MockTransport(handler),
    )
    rows, stale = await adapter.fetch_locations_near(latitude=25.61, longitude=85.14, limit=1)
    assert not stale and len(rows) == 1
    assert adapter.last_near_fetch_truncated is True
    assert adapter.health().outcome == "data"

    cached_rows, stale = await adapter.fetch_locations_near(latitude=25.61, longitude=85.14, limit=1)
    assert not stale and len(cached_rows) == 1
    assert adapter.last_near_fetch_truncated is True
    assert len(requests) == 1


async def test_openaq_coalesces_identical_concurrent_location_queries() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        await asyncio.sleep(0.02)
        return httpx.Response(200, json={"results": []})

    adapter = OpenAQv3Adapter(
        enabled=True,
        api_key="configured-test-key",
        http_transport=httpx.MockTransport(handler),
    )
    results = await asyncio.gather(
        adapter.fetch_locations_near(latitude=23.03457, longitude=72.53288, limit=5),
        adapter.fetch_locations_near(latitude=23.03457, longitude=72.53288, limit=5),
    )

    assert results == [([], False), ([], False)]
    assert len(requests) == 1


async def test_openaq_health_distinguishes_empty_timeout_and_rejected_credentials() -> None:
    empty = OpenAQv3Adapter(
        enabled=True,
        api_key="configured-test-key",
        max_retries=0,
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"results": []})),
    )
    rows, stale = await empty.fetch_locations_near(latitude=28.61, longitude=77.20)
    assert rows == [] and not stale
    assert empty.health().status == "available"
    assert empty.health().outcome == "empty"
    assert empty.health().authentication_rejected is False

    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("upstream read timeout")

    timed_out = OpenAQv3Adapter(
        enabled=True,
        api_key="configured-test-key",
        max_retries=0,
        http_transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(UpstreamAdapterError) as timeout_error:
        await timed_out.fetch_locations_near(latitude=28.61, longitude=77.20)
    assert timeout_error.value.code == "UPSTREAM_TIMEOUT"
    assert timed_out.health().outcome == "timeout"
    assert timed_out.health().authentication_rejected is False

    rejected = OpenAQv3Adapter(
        enabled=True,
        api_key="configured-test-key",
        max_retries=0,
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(401, json={"detail": "unauthorized"})),
    )
    with pytest.raises(UpstreamAdapterError) as auth_error:
        await rejected.fetch_locations_near(latitude=28.61, longitude=77.20)
    assert auth_error.value.code == "UPSTREAM_AUTH_ERROR"
    assert rejected.health().outcome == "provider_error"
    assert rejected.health().authentication_rejected is True

async def test_openaq_does_not_expose_an_untimed_historical_value_as_a_reading() -> None:
    historical = {
        "id": 13,
        "name": "Historical Delhi monitor",
        "country": {"code": "IN"},
        "coordinates": {"latitude": 28.61, "longitude": 77.20},
        "datetimeLast": {"utc": "2018-01-01T00:00:00Z"},
        "sensors": [{"id": 1300, "parameter": {"name": "pm25", "units": "µg/m³"}}],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations/13":
            return httpx.Response(200, json={"results": [historical]})
        if request.url.path == "/v3/locations/13/latest":
            return httpx.Response(200, json={"results": [{"sensorsId": 1300, "value": 88.4}]})
        return httpx.Response(404, json={"results": []})

    adapter = OpenAQv3Adapter(
        enabled=True,
        api_key="configured-test-key",
        http_transport=httpx.MockTransport(handler),
    )
    detail = await adapter.fetch_location_detail(13)
    assert detail.sensors["pm2_5"].value is None
    assert detail.freshness == "stale"
    assert adapter.health().outcome == "empty"

    def timestamped_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/locations/13":
            return httpx.Response(200, json={"results": [historical]})
        if request.url.path == "/v3/locations/13/latest":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"sensorsId": 1300, "value": 88.4, "datetime": {"utc": "2018-01-01T00:00:00Z"}}
                    ]
                },
            )
        return httpx.Response(404, json={"results": []})

    timestamped = OpenAQv3Adapter(
        enabled=True,
        api_key="configured-test-key",
        http_transport=httpx.MockTransport(timestamped_handler),
    )
    old_detail = await timestamped.fetch_location_detail(13)
    assert old_detail.sensors["pm2_5"].value == 88.4
    assert old_detail.sensors["pm2_5"].observed_at is not None
    assert old_detail.sensors["pm2_5"].observed_at.isoformat() == "2018-01-01T00:00:00+00:00"
    assert old_detail.freshness == "stale"


async def test_cpcb_health_distinguishes_empty_timeout_and_rejected_credentials() -> None:
    empty = CpcbOgdAdapter(
        enabled=True,
        api_key="configured-test-key",
        resource_id="test-resource",
        max_retries=0,
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"records": []})),
    )
    rows, stale = await empty.fetch_stations(limit=1)
    assert rows == [] and not stale
    assert empty.health().status == "available"
    assert empty.health().outcome == "empty"

    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("upstream read timeout")

    timed_out = CpcbOgdAdapter(
        enabled=True,
        api_key="configured-test-key",
        resource_id="test-resource",
        max_retries=0,
        http_transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(UpstreamAdapterError) as timeout_error:
        await timed_out.fetch_stations(limit=1)
    assert timeout_error.value.code == "UPSTREAM_TIMEOUT"
    assert timed_out.health().outcome == "timeout"
    assert timed_out.health().authentication_rejected is False

    rejected = CpcbOgdAdapter(
        enabled=True,
        api_key="configured-test-key",
        resource_id="test-resource",
        max_retries=0,
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(403, json={"error": "forbidden"})),
    )
    with pytest.raises(UpstreamAdapterError) as auth_error:
        await rejected.fetch_stations(limit=1)
    assert auth_error.value.code == "UPSTREAM_AUTH_ERROR"
    assert rejected.health().outcome == "provider_error"
    assert rejected.health().authentication_rejected is True

    rejected_body = CpcbOgdAdapter(
        enabled=True,
        api_key="configured-test-key",
        resource_id="test-resource",
        max_retries=0,
        http_transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, json={"error": {"message": "Invalid API key"}})
        ),
    )
    with pytest.raises(UpstreamAdapterError) as body_auth_error:
        await rejected_body.fetch_stations(limit=1)
    assert body_auth_error.value.code == "UPSTREAM_AUTH_ERROR"
    assert rejected_body.health().authentication_rejected is True

    rate_limited = CpcbOgdAdapter(
        enabled=True,
        api_key="configured-test-key",
        resource_id="test-resource",
        max_retries=0,
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(429)),
    )
    with pytest.raises(UpstreamAdapterError):
        await rate_limited.fetch_stations(limit=1)
    assert rate_limited.health().outcome == "rate_limited"


async def test_cpcb_retries_transient_connection_failures() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectError("temporary upstream connect failure", request=request)
        return httpx.Response(200, json={"records": []})

    adapter = CpcbOgdAdapter(
        enabled=True,
        api_key="configured-test-key",
        resource_id="test-resource",
        max_retries=1,
        retry_base_delay_seconds=0,
        http_transport=httpx.MockTransport(handler),
    )
    records, stale = await adapter.fetch_stations(limit=1)

    assert records == [] and stale is False
    assert calls == 2
    assert adapter.health().status == "available"
    assert adapter.health().outcome == "empty"


async def test_firms_valid_empty_csv_is_available_not_an_error() -> None:
    adapter = NasaFirmsAdapter(
        enabled=True,
        map_key="configured-test-key",
        http_transport=httpx.MockTransport(
            lambda _r: httpx.Response(
                200,
                text="latitude,longitude,acq_date,acq_time,satellite,instrument,confidence,frp,daynight\n",
            )
        ),
    )
    rows, stale = await adapter.fetch_hotspots(bbox=(85.0, 25.0, 86.0, 26.0), days=1)
    assert rows == [] and not stale
    assert adapter.health().status == "available"
    assert adapter.health().outcome == "empty"
    assert adapter.health().authentication_rejected is False


async def test_firms_rejected_credentials_are_not_reported_as_zero_detections() -> None:
    adapter = NasaFirmsAdapter(
        enabled=True,
        map_key="configured-test-key",
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(403, text="invalid map key")),
    )
    with pytest.raises(UpstreamAdapterError) as auth_error:
        await adapter.fetch_hotspots(bbox=(85.0, 25.0, 86.0, 26.0), days=1)
    assert auth_error.value.code == "UPSTREAM_AUTH_ERROR"
    assert adapter.health().outcome == "provider_error"
    assert adapter.health().authentication_rejected is True


async def test_weather_firms_and_geocoder_adapters() -> None:
    # Weather non-commercial guard
    blocked_weather = OpenMeteoWeatherAdapter(enabled=True, non_commercial_confirmed=False)
    with pytest.raises(UpstreamAdapterError):
        await blocked_weather.fetch_weather(latitude=28.61, longitude=77.20)

    weather_payload = {
        "latitude": 28.625,
        "longitude": 77.25,
        "hourly": {
            "time": ["2026-11-29T18:00", "2026-11-29T19:00"],
            "temperature_2m": [18.4, 17.9],
            "relative_humidity_2m": [68, 71],
            "precipitation": [0.0, 0.0],
            "wind_speed_10m": [6.5, 5.2],
            "wind_direction_10m": [290, 295],
        },
    }
    weather = OpenMeteoWeatherAdapter(
        enabled=True,
        non_commercial_confirmed=True,
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=weather_payload)),
    )
    w_data, _ = await weather.fetch_weather(latitude=28.61, longitude=77.20)
    assert w_data.source_kind == "weather_context"
    assert w_data.current is not None and w_data.current.wind_speed_10m_kmh in (6.5, 5.2)

    # A configurable URL must stay on the official HTTPS Open-Meteo endpoint.
    bad_weather_endpoint = OpenMeteoWeatherAdapter(
        enabled=True,
        non_commercial_confirmed=True,
        endpoint_url="http://127.0.0.1/v1/forecast",
    )
    with pytest.raises(UpstreamAdapterError) as bad_weather:
        await bad_weather_endpoint.fetch_weather(latitude=28.61, longitude=77.20)
    assert bad_weather.value.code == "OPEN_METEO_ENDPOINT_INVALID"

    async with httpx.AsyncClient() as client:
        bad_cams_endpoint = OpenMeteoCamsAdapter(
            client=client,
            logger=logging.getLogger("test"),
            endpoint_url="https://example.invalid/v1/air-quality",
        )
        with pytest.raises(UpstreamAdapterError) as bad_cams:
            await bad_cams_endpoint.fetch_dataset(28.61, 77.20)
        assert bad_cams.value.code == "OPEN_METEO_ENDPOINT_INVALID"

    # NASA FIRMS CSV parser
    firms_csv = (
        "latitude,longitude,brightness,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_t31,frp,daynight\n"
        "30.912,75.854,321.5,0.4,0.4,2026-11-29,0815,N,VIIRS,high,2.0NRT,292.1,14.8,D\n"
    )
    firms = NasaFirmsAdapter(
        enabled=True,
        map_key="firms-key",
        source="VIIRS_SNPP_NRT",
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(200, text=firms_csv)),
    )
    fires, _ = await firms.fetch_hotspots(bbox=(74.0, 29.0, 77.0, 32.0))
    assert len(fires) == 1
    assert fires[0].source_kind == "satellite_detection"
    assert fires[0].frp_mw == 14.8
    assert firms.source == "VIIRS_SNPP_NRT"


async def test_weather_coalesces_concurrent_requests_for_the_same_location(monkeypatch: pytest.MonkeyPatch) -> None:
    weather = OpenMeteoWeatherAdapter(enabled=True, non_commercial_confirmed=True)
    payload = {
        "latitude": 28.625,
        "longitude": 77.25,
        "hourly": {
            "time": ["2026-11-29T18:00"],
            "temperature_2m": [18.4],
            "relative_humidity_2m": [68],
            "precipitation": [0.0],
            "wind_speed_10m": [6.5],
            "wind_direction_10m": [290],
        },
    }
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def fake_fetch_remote(**_kwargs: object):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return weather._parse_payload(payload, latitude=28.61, longitude=77.20)

    monkeypatch.setattr(weather, "_fetch_remote", fake_fetch_remote)
    first = asyncio.create_task(weather.fetch_weather(latitude=28.61, longitude=77.20))
    second = asyncio.create_task(weather.fetch_weather(latitude=28.61, longitude=77.20))
    await started.wait()
    await asyncio.sleep(0)
    release.set()

    results = await asyncio.gather(first, second)
    assert calls == 1
    assert results[0][0] is results[1][0]
    assert all(stale is False for _, stale in results)


async def test_open_meteo_weather_marks_http_429_as_rate_limited() -> None:
    weather = OpenMeteoWeatherAdapter(
        enabled=True,
        non_commercial_confirmed=True,
        max_retries=0,
        http_transport=httpx.MockTransport(lambda _request: httpx.Response(429)),
    )
    with pytest.raises(UpstreamAdapterError) as failure:
        await weather.fetch_weather(latitude=28.61, longitude=77.20)

    assert failure.value.code == "UPSTREAM_RATE_LIMITED"
    assert weather.health().status == "unavailable"
    assert weather.health().outcome == "rate_limited"


async def test_nasa_firms_rejects_unsupported_source_and_200_error_text() -> None:
    unsupported = NasaFirmsAdapter(enabled=True, map_key="test-key", source="WORLD")
    assert unsupported.is_configured() is False
    with pytest.raises(UpstreamAdapterError) as invalid_source:
        await unsupported.fetch_hotspots(bbox=(85.0, 25.5, 85.3, 25.8))
    assert invalid_source.value.code == "NASA_FIRMS_INVALID_SOURCE"

    rejected_key = NasaFirmsAdapter(
        enabled=True,
        map_key="test-key",
        http_transport=httpx.MockTransport(
            lambda _request: httpx.Response(200, text="Invalid MAP_KEY")
        ),
    )
    with pytest.raises(UpstreamAdapterError) as auth_error:
        await rejected_key.fetch_hotspots(bbox=(85.0, 25.5, 85.3, 25.8))
    assert auth_error.value.code == "UPSTREAM_AUTH_ERROR"
    assert rejected_key.health().status == "unavailable"

    offline_geocoder = PlacesGeocoderAdapter(
        provider="nominatim",
        http_transport=httpx.MockTransport(lambda _r: httpx.Response(503)),
    )
    new_delhi = await offline_geocoder.search_places("New Delhi")
    assert len(new_delhi) == 1
    assert new_delhi[0].short_name == "Delhi"
    assert new_delhi[0].provider == "local_index"
    assert (new_delhi[0].latitude, new_delhi[0].longitude) == (28.6139, 77.209)
    assert offline_geocoder.health().status == "unavailable"
    assert offline_geocoder.health().outcome == "provider_error"

    # Geocoder short query validation + 1 req/s Nominatim rate limit
    geocoder = PlacesGeocoderAdapter(
        provider="nominatim",
        http_transport=httpx.MockTransport(
            lambda _r: httpx.Response(
                200,
                json=[{"lat": "9.9312", "lon": "76.2673", "display_name": "Kochi, Kerala, India", "address": {"city": "Kochi", "state": "Kerala", "country_code": "in"}}],
            )
        ),
    )
    with pytest.raises(APIError) as exc_short:
        await geocoder.search_places("k")
    assert exc_short.value.status_code == 422

    first = await geocoder.search_places("Kochi")
    assert len(first) == 1 and first[0].short_name == "Kochi"
    # Second distinct un-cached query within 1.1s triggers global 1 req/s rate guard cleanly
    with pytest.raises(APIError) as exc_rate:
        await geocoder.search_places("Trivandrum")
    assert exc_rate.value.status_code == 429


async def test_configured_provider_failure_is_not_reported_as_loading() -> None:
    """A configured provider becomes unavailable after its first real failure.

    This prevents deployment/configuration state from being mistaken for a
    verified upstream response in `/source-status` or `/health`.
    """
    failing_transport = httpx.MockTransport(lambda _r: httpx.Response(503, json={"results": []}))

    cpcb = CpcbOgdAdapter(
        enabled=True,
        api_key="test-key",
        resource_id="resource-id",
        max_retries=0,
        http_transport=failing_transport,
    )
    with pytest.raises(UpstreamAdapterError):
        await cpcb.fetch_stations(limit=1)
    assert cpcb.health().status == "unavailable"

    openaq = OpenAQv3Adapter(
        enabled=True,
        api_key="test-key",
        max_retries=0,
        http_transport=failing_transport,
    )
    with pytest.raises(UpstreamAdapterError):
        await openaq.fetch_locations_near(latitude=28.61, longitude=77.20, limit=1)
    assert openaq.health().status == "unavailable"

    weather = OpenMeteoWeatherAdapter(
        enabled=True,
        non_commercial_confirmed=True,
        max_retries=0,
        http_transport=failing_transport,
    )
    with pytest.raises(UpstreamAdapterError):
        await weather.fetch_weather(latitude=28.61, longitude=77.20)
    assert weather.health().status == "unavailable"

    firms = NasaFirmsAdapter(
        enabled=True,
        map_key="test-key",
        http_transport=failing_transport,
    )
    with pytest.raises(UpstreamAdapterError):
        await firms.fetch_hotspots(bbox=(76.8, 28.4, 77.3, 28.9))
    assert firms.health().status == "unavailable"


async def test_nasa_firms_serves_stale_cache_after_network_interruption() -> None:
    """A raw transport failure must use the same stale-cache path as HTTP errors."""
    firms_csv = (
        "latitude,longitude,acq_date,acq_time,satellite,instrument,confidence,frp,daynight\n"
        "30.912,75.854,2026-11-29,0815,N,VIIRS,high,14.8,D\n"
    )
    calls = 0

    def transport_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(200, text=firms_csv)
        raise httpx.ConnectError("network interrupted", request=request)

    firms = NasaFirmsAdapter(
        enabled=True,
        map_key="test-key",
        fresh_ttl_seconds=1,
        stale_ttl_seconds=30,
        http_transport=httpx.MockTransport(transport_handler),
    )
    bbox = (74.0, 29.0, 77.0, 32.0)
    initial, stale = await firms.fetch_hotspots(bbox=bbox)
    assert len(initial) == 1 and stale is False

    await asyncio.sleep(1.05)
    cached, stale = await firms.fetch_hotspots(bbox=bbox)
    assert len(cached) == 1 and stale is True
    assert firms.health().status == "stale"
