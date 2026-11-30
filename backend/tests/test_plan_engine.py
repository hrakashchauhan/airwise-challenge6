"""Tests for deterministic recommendation rules, budget bounds, and safety guardrails."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.config import Settings
from app.data.evidence import EVIDENCE_REGISTRY
from app.main import create_app
from app.schemas.api import ForecastPoint, ForecastResponse, PlanRequest, PollutantValue, SourceMetadata
from app.services.recommendation_engine import build_daily_plan, classify_concentration_tier
from tests.conftest import json_transport, make_open_meteo_payload

ALL_PERSONAS = (
    "resident",
    "student_commuter",
    "outdoor_worker",
    "caregiver",
    "household_cook",
    "older_adult",
)


def test_backend_cams_forecast_drives_pollutant_specific_precaution_window() -> None:
    payload = make_open_meteo_payload(
        hours=48,
        pm25_value=10.0,
        pm10_value=15.0,
        no2_value=20.0,
        o3_value=25.0,
        so2_value=12.0,
        co_value=600.0,
    )
    payload["hourly"]["ozone"][14] = 165.0
    settings = Settings(
        _env_file=None,
        app_env="test",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=True,
        upstream_retry_base_delay_seconds=0.0,
    )
    app = create_app(settings, http_transport=json_transport(200, payload))

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/plan",
            json={
                "persona": "resident",
                "budget_preference": "flexible",
                "routine": ["exercise"],
                "air_record_type": "unknown",
                "latitude": 9.9312,
                "longitude": 76.2673,
            },
        )

    assert response.status_code == 200
    plan = response.json()
    assert plan["record_type"] == "forecast"
    forecast_action = next(action for action in plan["actions"] if action["id"] == "ACT_FORECAST_ACTIVITY_WINDOW")
    assert "O3=165.0 ug/m3" in forecast_action["why"]
    assert "IST" in forecast_action["timing"]
    assert forecast_action["data_source_ref"].startswith("Open-Meteo Air Quality API (CAMS Global)")
    assert "not an official AQI" in forecast_action["why"]
    assert any("do not measure indoor carbon monoxide" in limitation for limitation in plan["limitations"])
    assert not any(action["id"] in ("ACT_FIT_RESPIRATOR_HIGH_EXPOSURE", "ACT_PORTABLE_HEPA_BEDROOM") for action in plan["actions"])


def test_plan_forecast_outage_uses_current_data_and_says_forecast_missing() -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        airwise_data_mode="live",
        airwise_enable_cams_forecast=True,
        upstream_max_retries=0,
        upstream_retry_base_delay_seconds=0.0,
    )
    app = create_app(settings, http_transport=json_transport(429, {"error": "rate limited"}))

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/plan",
            json={
                "persona": "resident",
                "budget_preference": "no_cost",
                "air_record_type": "observation",
                "quality_status": "valid",
                "source_name": "OpenAQ station",
                "pollutants": [{"pollutant": "pm2_5", "value": 20.0, "unit": "ug/m3", "averaging_period": "1h"}],
                "latitude": 9.9312,
                "longitude": 76.2673,
            },
        )

    assert response.status_code == 200
    plan = response.json()
    assert plan["record_type"] == "observation"
    assert not any(action["id"] == "ACT_FORECAST_ACTIVITY_WINDOW" for action in plan["actions"])
    assert any("could not retrieve a verified fresh model forecast" in limitation.lower() for limitation in plan["limitations"])


def test_pollutant_planning_band_uses_highest_supported_species_and_keeps_co_unclassified() -> None:
    pm25 = PollutantValue(pollutant="pm2_5", value=12.0, unit="ug/m3", averaging_period="1h")
    ozone = PollutantValue(pollutant="o3", value=165.0, unit="ug/m3", averaging_period="1h")
    co = PollutantValue(pollutant="co", value=600.0, unit="ug/m3", averaging_period="1h")

    tier, basis = classify_concentration_tier([pm25, ozone, co])
    assert tier == "elevated"
    assert "O3=165.0 ug/m3" in basis
    assert "CO=600.0 ug/m3 (not tiered)" in basis
    assert classify_concentration_tier([co])[0] == "unknown"


def test_stale_or_demo_forecast_never_drives_a_new_precaution_band() -> None:
    point_time = datetime.now(timezone.utc) + timedelta(hours=3)
    pollutants = [
        PollutantValue(pollutant="pm2_5", value=120.0, unit="ug/m3", averaging_period="1h"),
    ]
    stale_forecast = ForecastResponse(
        record_type="forecast",
        source=SourceMetadata(
            provider="open_meteo_cams",
            source_name="CAMS Global",
            data_kind="model_forecast",
        ),
        retrieved_at=datetime.now(timezone.utc),
        quality_status="stale",
        points=[ForecastPoint(valid_time=point_time, pollutants=pollutants)],
        limitations=["stale"],
    )
    request = PlanRequest(persona="resident", budget_preference="flexible", latitude=9.9, longitude=76.2)

    plan = build_daily_plan(request, forecast=stale_forecast)
    assert plan.record_type == "unknown"
    assert not any(action.id == "ACT_FORECAST_ACTIVITY_WINDOW" for action in plan.actions)
    assert any("quality is stale" in limitation.lower() for limitation in plan.limitations)


def test_all_personas_and_strict_no_cost_budget(demo_app) -> None:
    with TestClient(demo_app) as client:
        for persona in ALL_PERSONAS:
            resp = client.post(
                "/api/v1/plan",
                json={
                    "persona": persona,
                    "budget_preference": "no_cost",
                    "routine": ["commute", "home"],
                    "air_record_type": "forecast",
                    "pollutants": [
                        {
                            "pollutant": "pm2_5",
                            "value": 105.0,
                            "unit": "μg/m³",
                            "averaging_period": "1h_model_step",
                        }
                    ],
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["record_type"] == "forecast"
            assert 2 <= len(data["actions"]) <= 4
            for action in data["actions"]:
                assert action["cost_band"] == "no_cost"
                assert action["evidence_ids"]
                assert all(eid in EVIDENCE_REGISTRY for eid in action["evidence_ids"])
                text_blob = f"{action['title']} {action['why']}".lower()
                assert "inhaled dose" not in text_blob
                assert "stop taking" not in text_blob
                assert "cleanest route" not in text_blob


def test_conditional_indoor_guidance_never_blanket_closes_during_cooking_smoke(demo_app) -> None:
    with TestClient(demo_app) as client:
        # High outdoor PM2.5 BUT active indoor cooking/smoke -> must vent smoke, not blanket seal
        resp = client.post(
            "/api/v1/plan",
            json={
                "persona": "household_cook",
                "budget_preference": "low_cost",
                "routine": ["cooking"],
                "indoor_context": {
                    "cooking_or_combustion_present": True,
                    "visible_smoke": True,
                    "ventilation_limited": False,
                },
                "air_record_type": "forecast",
                "pollutants": [
                    {
                        "pollutant": "pm2_5",
                        "value": 140.0,
                        "unit": "μg/m³",
                        "averaging_period": "1h_model_step",
                    }
                ],
            },
        )
        assert resp.status_code == 200
        indoor_action = resp.json()["actions"][0]
        assert "vent" in indoor_action["title"].lower() or "smoke" in indoor_action["title"].lower()

        # Ventilation limited + cooking smoke -> source control + short burst
        resp_limited = client.post(
            "/api/v1/plan",
            json={
                "persona": "resident",
                "budget_preference": "no_cost",
                "indoor_context": {
                    "cooking_or_combustion_present": True,
                    "visible_smoke": False,
                    "ventilation_limited": True,
                },
                "air_record_type": "demo",
                "pollutants": [],
            },
        )
        assert resp_limited.status_code == 200
        data_limited = resp_limited.json()
        assert data_limited["actions"][0]["id"] == "ACT_INDOOR_SOURCE_CONTROL_LIMITED_VENT"
        assert any("DEMO — NOT LIVE DATA" in lim for lim in data_limited["limitations"])


def test_missing_pollutants_yields_unknown_record_type_and_honest_limitations(demo_app) -> None:
    with TestClient(demo_app) as client:
        resp = client.post(
            "/api/v1/plan",
            json={
                "persona": "outdoor_worker",
                "budget_preference": "flexible",
                "routine": ["outdoor_work"],
            },
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["record_type"] == "unknown"
    assert any("incomplete or unavailable" in lim.lower() for lim in data["limitations"])


def test_recommendation_edge_cases_missing_pm_stale_units_and_contradictory_prefs(demo_app) -> None:
    with TestClient(demo_app) as client:
        # 1. Missing PM2.5, stale forecast -> explicit limitations, capped priority, no paid gear
        stale_resp = client.post(
            "/api/v1/plan",
            json={
                "persona": "resident",
                "budget_preference": "flexible",
                "routine": ["exercise"],
                "goals": ["outdoor_fitness", "reduce_dust"],
                "air_record_type": "forecast",
                "quality_status": "stale",
                "source_name": "Open-Meteo CAMS",
                "time_of_day": "morning",
                "pollutants": [
                    {"pollutant": "pm2_5", "value": None, "unit": "μg/m³", "averaging_period": "1h"},
                    {"pollutant": "pm10", "value": 145.0, "unit": "μg/m³", "averaging_period": "1h"},
                ],
            },
        )
        assert stale_resp.status_code == 200
        stale_data = stale_resp.json()
        assert any("stale forecast warning" in lim.lower() for lim in stale_data["limitations"])
        assert any("pm2.5 reading was unavailable" in lim.lower() for lim in stale_data["limitations"])
        for act in stale_data["actions"]:
            assert act["relevant_pollutant_or_condition"]
            assert act["priority"] in ("high", "medium", "low")
            assert "Open-Meteo CAMS" in act["data_source_ref"]
            assert act["id"] != "ACT_PORTABLE_HEPA_BEDROOM"

        # 2. Incompatible unit (ppm instead of ug/m3) -> omitted from numeric tiering
        unit_resp = client.post(
            "/api/v1/plan",
            json={
                "persona": "student_commuter",
                "budget_preference": "no_cost",
                "air_record_type": "observation",
                "pollutants": [
                    {"pollutant": "pm2_5", "value": 99.0, "unit": "ppm", "averaging_period": "1h"},
                ],
            },
        )
        assert unit_resp.status_code == 200
        assert any("incompatible" in lim.lower() for lim in unit_resp.json()["limitations"])

        # 3. Overlapping / contradictory preferences + missing PM10 -> deduplicated actions
        overlap_resp = client.post(
            "/api/v1/plan",
            json={
                "persona": "household_cook",
                "budget_preference": "no_cost",
                "routine": ["cooking", "exercise", "outdoor_work"],
                "goals": ["cleaner_cooking", "outdoor_fitness"],
                "indoor_context": {
                    "cooking_or_combustion_present": True,
                    "visible_smoke": True,
                    "ventilation_limited": True,
                },
                "air_record_type": "demo",
                "pollutants": [
                    {"pollutant": "pm2_5", "value": 70.0, "unit": "μg/m³", "averaging_period": "1h"},
                    {"pollutant": "pm10", "value": None, "unit": "μg/m³", "averaging_period": "1h"},
                ],
            },
        )
        assert overlap_resp.status_code == 200
        overlap_data = overlap_resp.json()
        ids = [a["id"] for a in overlap_data["actions"]]
        assert len(ids) == len(set(ids))
        assert all(a["cost_band"] == "no_cost" for a in overlap_data["actions"])
        assert overlap_data["actions"][0]["priority"] == "high"

