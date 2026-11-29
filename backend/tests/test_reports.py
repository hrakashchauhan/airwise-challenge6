"""Tests for deterministic history reports, trend compatibility, missing data, and timezone windows."""
from __future__ import annotations

from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient

from app.schemas.api import ActionHistoryItem, AirCheckHistoryItem, PlanHistoryItem
from app.services.report_service import compute_history_report
from tests.test_authenticated_api import _FakeAuthEnv, _settings
from app.main import create_app


def _make_check(
    check_id: str,
    saved_at: datetime,
    *,
    record_type: str = "forecast",
    provider: str = "open_meteo_cams",
    pm25: float | None = 50.0,
    pm25_unit: str = "μg/m³",
    pm10: float | None = 90.0,
    imported: bool = False,
) -> AirCheckHistoryItem:
    if imported:
        return AirCheckHistoryItem(
            id=check_id,
            saved_at=saved_at,
            location_snapshot={"city": "Patna", "state": "Imported from device"},
            data_snapshot={"imported_from_device": True, "mode": "demo", "actions_completed": []},
        )
    return AirCheckHistoryItem(
        id=check_id,
        saved_at=saved_at,
        location_snapshot={"city": "Delhi", "state": "Delhi"},
        data_snapshot={
            "record_type": record_type,
            "quality_status": "demo" if record_type == "demo" else "valid",
            "source": {"provider": provider, "source_name": provider},
            "pollutants": [
                {"pollutant": "pm2_5", "value": pm25, "unit": pm25_unit, "averaging_period": "1h"},
                {"pollutant": "pm10", "value": pm10, "unit": "μg/m³", "averaging_period": "1h"},
            ],
        },
    )


def test_empty_history_and_single_point_reports() -> None:
    now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    empty = compute_history_report(
        report_kind="weekly",
        days=7,
        tz_name="Asia/Kolkata",
        checks=[],
        plans=[],
        actions=[],
        now_utc=now,
    )
    assert empty.coverage.coverage_percent == 0.0
    assert empty.coverage.low_data is True
    assert empty.action_completion.completion_rate_percent is None
    pm25_empty = next(t for t in empty.pollutant_trends if t.pollutant == "pm2_5")
    assert pm25_empty.status == "missing"
    assert "does not indicate clean air" in (pm25_empty.note or "").lower()

    one = compute_history_report(
        report_kind="weekly",
        days=7,
        tz_name="Asia/Kolkata",
        checks=[_make_check("c1", datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc), pm25=62.0)],
        plans=[],
        actions=[],
        now_utc=now,
    )
    assert one.coverage.live_checks == 1
    assert one.coverage.low_data is True
    pm25_one = next(t for t in one.pollutant_trends if t.pollutant == "pm2_5")
    assert pm25_one.status == "insufficient_data"
    assert pm25_one.average_value == 62.0
    assert pm25_one.trend_direction == "insufficient_data"


def test_comparable_trends_demo_exclusion_and_incompatible_sources_or_units() -> None:
    now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    # 1. Comparable increasing PM2.5 + Demo check excluded from stats
    checks = [
        _make_check("c1", datetime(2026, 11, 27, 8, 0, tzinfo=timezone.utc), pm25=40.0, pm10=None),
        _make_check("c2", datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc), pm25=60.0, pm10=None),
        _make_check("c3", datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc), pm25=80.0, pm10=None),
        _make_check("c_demo", datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc), record_type="demo", pm25=999.0),
        _make_check("c_imp", datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc), imported=True),
    ]
    plans = [
        PlanHistoryItem(
            id="p1",
            saved_at=datetime(2026, 11, 29, 8, 5, tzinfo=timezone.utc),
            location_snapshot={"city": "Delhi", "state": "Delhi"},
            plan_snapshot={"actions": [{"id": "ACT_1", "title": "Vent smoke"}]},
        )
    ]
    actions = [
        ActionHistoryItem(
            id="a1",
            action_id="ACT_1",
            rule_id="ACT_1",
            rule_version="airwise-rules-1.0.0",
            title_snapshot="Vent smoke",
            status="completed",
            status_updated_at=datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc),
        )
    ]
    rep = compute_history_report(
        report_kind="weekly",
        days=7,
        tz_name="Asia/Kolkata",
        checks=checks,
        plans=plans,
        actions=actions,
        now_utc=now,
    )
    assert rep.coverage.live_checks == 3
    assert rep.coverage.demo_checks == 1
    assert rep.coverage.imported_checks == 1
    assert rep.saved_plans_count == 1
    assert rep.action_completion.completion_rate_percent == 100.0
    pm25 = next(t for t in rep.pollutant_trends if t.pollutant == "pm2_5")
    assert pm25.status == "comparable"
    assert pm25.average_value == 60.0
    assert pm25.delta == 40.0
    assert pm25.trend_direction == "increasing"
    pm10 = next(t for t in rep.pollutant_trends if t.pollutant == "pm10")
    assert pm10.status == "missing"

    # 2. Mixed source types (forecast vs observation) -> not_comparable
    mixed_sources = compute_history_report(
        report_kind="weekly",
        days=7,
        tz_name="Asia/Kolkata",
        checks=[
            _make_check("m1", datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc), record_type="forecast", pm25=40.0),
            _make_check("m2", datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc), record_type="observation", provider="cpcb_ogd", pm25=90.0),
        ],
        plans=[],
        actions=[],
        now_utc=now,
    )
    pm25_mixed_src = next(t for t in mixed_sources.pollutant_trends if t.pollutant == "pm2_5")
    assert pm25_mixed_src.status == "mixed_incompatible"
    assert pm25_mixed_src.comparable is False
    assert pm25_mixed_src.average_value is None

    # 3. Mixed units (ug/m3 vs ppm) -> not_comparable
    mixed_units = compute_history_report(
        report_kind="weekly",
        days=7,
        tz_name="Asia/Kolkata",
        checks=[
            _make_check("u1", datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc), pm25=40.0, pm25_unit="μg/m³"),
            _make_check("u2", datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc), pm25=0.05, pm25_unit="ppm"),
        ],
        plans=[],
        actions=[],
        now_utc=now,
    )
    pm25_mixed_unit = next(t for t in mixed_units.pollutant_trends if t.pollutant == "pm2_5")
    assert pm25_mixed_unit.status == "mixed_incompatible"
    assert pm25_mixed_unit.trend_direction == "not_comparable"


def test_timezone_boundary_and_report_endpoints() -> None:
    # 2026-11-28T19:00:00Z is 2026-11-29 00:30 IST -> falls inside 1-day IST report for 2026-11-29, outside UTC 2026-11-29!
    boundary_check = _make_check("b1", datetime(2026, 11, 28, 19, 0, tzinfo=timezone.utc), pm25=55.0)
    now = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)

    ist_daily = compute_history_report(
        report_kind="daily", days=1, tz_name="Asia/Kolkata", checks=[boundary_check], plans=[], actions=[], now_utc=now
    )
    utc_daily = compute_history_report(
        report_kind="daily", days=1, tz_name="UTC", checks=[boundary_check], plans=[], actions=[], now_utc=now
    )
    assert ist_daily.coverage.total_checks == 1
    assert ist_daily.timeline[0].local_date == "2026-11-29"
    assert utc_daily.coverage.total_checks == 0

    # Test HTTP report endpoints & invalid timezone -> 422
    auth_env = _FakeAuthEnv()
    uid = "11111111-1111-1111-1111-111111111111"
    tok = auth_env.make_token(sub=uid)

    def db_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/air_check_history"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "11111111-2222-3333-4444-555555555555",
                        "user_id": uid,
                        "saved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "location_snapshot": {"city": "Delhi", "state": "Delhi"},
                        "data_snapshot": {
                            "record_type": "forecast",
                            "quality_status": "valid",
                            "source": {"provider": "open_meteo_cams"},
                            "pollutants": [{"pollutant": "pm2_5", "value": 72.0, "unit": "μg/m³", "averaging_period": "1h"}],
                        },
                    }
                ],
            )
        return httpx.Response(200, json=[])

    app = create_app(_settings(), http_transport=httpx.MockTransport(db_handler), jwk_client=auth_env.jwk_client)
    headers = {"Authorization": f"Bearer {tok}"}
    with TestClient(app) as client:
        assert client.get("/api/v1/me/reports/summary?days=7&tz=Invalid/Zone", headers=headers).status_code == 422
        weekly = client.get("/api/v1/me/reports/weekly", headers=headers)
        monthly = client.get("/api/v1/me/reports/monthly", headers=headers)
        trends = client.get("/api/v1/me/reports/trends?pollutant=pm2_5", headers=headers)
        coverage = client.get("/api/v1/me/reports/coverage", headers=headers)

    assert weekly.status_code == 200 and weekly.json()["report_kind"] == "weekly"
    assert monthly.status_code == 200 and monthly.json()["report_kind"] == "monthly"
    assert trends.status_code == 200 and len(trends.json()["pollutant_trends"]) == 1
    assert coverage.status_code == 200 and coverage.json()["coverage"]["live_checks"] == 1
