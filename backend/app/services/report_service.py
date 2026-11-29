"""Deterministic history and trend report builder over persisted user records."""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.errors import APIError
from app.schemas.api import (
    ActionCompletionSummary,
    ActionHistoryItem,
    ActionStatus,
    AirCheckHistoryItem,
    CoverageReportResponse,
    CoverageSummary,
    HistoryReportResponse,
    PlanHistoryItem,
    PollutantName,
    PollutantTrendReport,
    RecommendationSummaryItem,
    SourceBreakdownItem,
    TimelineCheckSummary,
    TrendsReportResponse,
)
from app.security.auth import AuthenticatedSession
from app.services.supabase_store import SupabaseUserDataStore

_POLLUTANTS: tuple[PollutantName, ...] = ("pm2_5", "pm10", "no2", "o3", "so2", "co")
_MAX_REPORT_PAGES = 10
_REPORT_PAGE_SIZE = 50


def _resolve_timezone(tz_name: str) -> ZoneInfo:
    cleaned = (tz_name or "").strip() or "Asia/Kolkata"
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise APIError(422, "INVALID_TIMEZONE", f"Unsupported IANA timezone: '{cleaned}'.") from exc


def _extract_check_meta(item: AirCheckHistoryItem) -> tuple[str, str, str | None, str]:
    snap = item.data_snapshot
    loc = item.location_snapshot
    city = str(loc.get("city") or "Unknown location")
    if snap.get("imported_from_device") is True:
        return "imported_device", "device_local", None, city
    record_type = str(snap.get("record_type") or "unknown")
    source = snap.get("source")
    provider = str(source.get("provider")) if isinstance(source, dict) and source.get("provider") else "unknown"
    quality_status = str(snap.get("quality_status")) if snap.get("quality_status") is not None else None
    return record_type, provider, quality_status, city


@dataclass(frozen=True)
class _PollutantSample:
    saved_at: datetime
    value: float
    unit: str
    record_type: str
    provider: str


def _extract_pollutant_samples(
    checks: list[AirCheckHistoryItem],
) -> dict[PollutantName, list[_PollutantSample]]:
    grouped: dict[PollutantName, list[_PollutantSample]] = {name: [] for name in _POLLUTANTS}
    for check in checks:
        record_type, provider, quality_status, _ = _extract_check_meta(check)
        # Never mix fictional demo fixtures or imported device notes into pollutant statistics.
        if record_type in ("demo", "imported_device") or quality_status == "demo":
            continue
        raw_pollutants = check.data_snapshot.get("pollutants")
        if not isinstance(raw_pollutants, list):
            continue
        for entry in raw_pollutants:
            if not isinstance(entry, dict):
                continue
            pname = entry.get("pollutant")
            if pname not in grouped:
                continue
            raw_val = entry.get("value")
            if raw_val is None or isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                continue
            val = float(raw_val)
            if not math.isfinite(val) or val < 0.0:
                continue
            unit = str(entry.get("unit") or "unit_unspecified").strip() or "unit_unspecified"
            grouped[pname].append(
                _PollutantSample(
                    saved_at=check.saved_at,
                    value=val,
                    unit=unit,
                    record_type=record_type,
                    provider=provider,
                )
            )
    return grouped


def _compute_pollutant_trend(
    pollutant: PollutantName,
    samples: list[_PollutantSample],
) -> PollutantTrendReport:
    if not samples:
        return PollutantTrendReport(
            pollutant=pollutant,
            status="missing",
            comparable=False,
            unit=None,
            record_type=None,
            provider=None,
            sample_count=0,
            trend_direction="insufficient_data",
            note="No verified pollutant readings saved in this period. Missing data does not indicate clean air.",
        )

    signatures = {(s.unit, s.record_type, s.provider) for s in samples}
    if len(signatures) > 1:
        sig_desc = ", ".join(sorted(f"{rt}/{prov} [{unit}]" for unit, rt, prov in signatures))
        return PollutantTrendReport(
            pollutant=pollutant,
            status="mixed_incompatible",
            comparable=False,
            unit=None,
            record_type=None,
            provider=None,
            sample_count=len(samples),
            trend_direction="not_comparable",
            note=(
                f"Cannot compute trend across incompatible units or source types ({sig_desc}). "
                "Keep forecasts, observations, and units separate."
            ),
        )

    ordered = sorted(samples, key=lambda s: s.saved_at)
    unit, record_type, provider = next(iter(signatures))
    values = [s.value for s in ordered]
    earliest = round(values[0], 2)
    latest = round(values[-1], 2)
    avg_val = round(sum(values) / len(values), 2)
    min_val = round(min(values), 2)
    max_val = round(max(values), 2)

    if len(ordered) == 1:
        return PollutantTrendReport(
            pollutant=pollutant,
            status="insufficient_data",
            comparable=True,
            unit=unit,
            record_type=record_type,
            provider=provider,
            sample_count=1,
            earliest_value=earliest,
            latest_value=latest,
            average_value=avg_val,
            min_value=min_val,
            max_value=max_val,
            delta=None,
            trend_direction="insufficient_data",
            note="Only 1 comparable reading saved; save checks across multiple times/days to compute a trend.",
        )

    delta = round(latest - earliest, 2)
    tolerance = max(1.0, abs(earliest) * 0.05)
    if abs(delta) <= tolerance:
        direction: Literal["increasing", "decreasing", "stable"] = "stable"
    elif delta > 0:
        direction = "increasing"
    else:
        direction = "decreasing"

    return PollutantTrendReport(
        pollutant=pollutant,
        status="comparable",
        comparable=True,
        unit=unit,
        record_type=record_type,
        provider=provider,
        sample_count=len(ordered),
        earliest_value=earliest,
        latest_value=latest,
        average_value=avg_val,
        min_value=min_val,
        max_value=max_val,
        delta=delta,
        trend_direction=direction,
        note=f"Computed strictly from {len(ordered)} comparable {record_type} readings ({provider}, {unit}).",
    )


def compute_history_report(
    *,
    report_kind: Literal["daily", "weekly", "monthly", "custom"],
    days: int,
    tz_name: str,
    checks: list[AirCheckHistoryItem],
    plans: list[PlanHistoryItem],
    actions: list[ActionHistoryItem],
    now_utc: datetime | None = None,
) -> HistoryReportResponse:
    """Pure deterministic report synthesis over saved user records."""
    tz_info = _resolve_timezone(tz_name)
    ref_utc = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    period_end: date = ref_utc.astimezone(tz_info).date()
    period_start: date = period_end - timedelta(days=days - 1)

    window_start_utc = datetime.combine(period_start, time.min, tzinfo=tz_info).astimezone(timezone.utc)
    window_end_utc = datetime.combine(period_end, time.max, tzinfo=tz_info).astimezone(timezone.utc)

    in_window_checks = [
        c for c in checks if window_start_utc <= c.saved_at.astimezone(timezone.utc) <= window_end_utc
    ]
    in_window_plans = [
        p for p in plans if window_start_utc <= p.saved_at.astimezone(timezone.utc) <= window_end_utc
    ]
    in_window_actions = [
        a for a in actions if window_start_utc <= a.status_updated_at.astimezone(timezone.utc) <= window_end_utc
    ]

    source_counter: Counter[tuple[str, str]] = Counter()
    all_dates: set[date] = set()
    live_dates: set[date] = set()
    live_checks = 0
    demo_checks = 0
    imported_checks = 0
    timeline: list[TimelineCheckSummary] = []

    for item in sorted(in_window_checks, key=lambda c: c.saved_at, reverse=True):
        record_type, provider, quality_status, city = _extract_check_meta(item)
        source_counter[(record_type, provider)] += 1
        local_dt = item.saved_at.astimezone(tz_info)
        local_day = local_dt.date()
        all_dates.add(local_day)

        if record_type == "imported_device":
            imported_checks += 1
        elif record_type == "demo" or quality_status == "demo":
            demo_checks += 1
        else:
            live_checks += 1
            live_dates.add(local_day)

        pm25_val: float | None = None
        pm25_unit: str | None = None
        if record_type not in ("demo", "imported_device") and quality_status != "demo":
            raw_p = item.data_snapshot.get("pollutants")
            if isinstance(raw_p, list):
                for p in raw_p:
                    if isinstance(p, dict) and p.get("pollutant") == "pm2_5" and isinstance(p.get("value"), (int, float)) and not isinstance(p.get("value"), bool):
                        pm25_val = round(float(p["value"]), 2)
                        pm25_unit = str(p.get("unit") or "") or None
                        break

        timeline.append(
            TimelineCheckSummary(
                id=item.id,
                saved_at=item.saved_at,
                local_date=local_day.isoformat(),
                city=city,
                record_type=record_type,
                provider=provider,
                quality_status=quality_status,
                pm2_5=pm25_val,
                pm2_5_unit=pm25_unit,
            )
        )

    days_with_checks = len(all_dates)
    days_with_live_checks = len(live_dates)
    missing_days_count = max(0, days - days_with_checks)
    coverage_percent = round((days_with_checks / days) * 100.0, 1) if days > 0 else 0.0

    missing_warnings: list[str] = []
    if len(in_window_checks) == 0:
        missing_warnings.append(
            f"No saved air checks exist between {period_start.isoformat()} and {period_end.isoformat()} ({tz_info.key}). Missing data does not mean clean air."
        )
    else:
        if missing_days_count > 0:
            missing_warnings.append(
                f"{missing_days_count} of {days} days in this period have no saved air checks; gaps are not interpolated or assumed clean."
            )
        if demo_checks > 0:
            missing_warnings.append(
                f"{demo_checks} saved record(s) are DEMO — NOT LIVE DATA fixtures and are excluded from pollutant statistics."
            )
        if imported_checks > 0:
            missing_warnings.append(
                f"{imported_checks} record(s) were imported from device-local history without pollutant time-series values."
            )
        if live_checks == 0:
            missing_warnings.append("No live forecast or observation snapshots were saved during this window.")

    low_data = live_checks < 2
    low_data_guidance = (
        "Low data coverage: save at least 2 live air-quality checks on separate days to unlock reliable pollutant trend comparisons."
        if low_data
        else None
    )

    coverage = CoverageSummary(
        days_requested=days,
        days_with_checks=days_with_checks,
        days_with_live_checks=days_with_live_checks,
        missing_days_count=missing_days_count,
        coverage_percent=coverage_percent,
        total_checks=len(in_window_checks),
        live_checks=live_checks,
        demo_checks=demo_checks,
        imported_checks=imported_checks,
        low_data=low_data,
        low_data_guidance=low_data_guidance,
        missing_data_warnings=missing_warnings,
    )

    source_breakdown = [
        SourceBreakdownItem(record_type=rt, provider=prov, count=cnt)
        for (rt, prov), cnt in sorted(source_counter.items())
    ]

    samples_by_pollutant = _extract_pollutant_samples(in_window_checks)
    pollutant_trends = [
        _compute_pollutant_trend(pname, samples_by_pollutant[pname]) for pname in _POLLUTANTS
    ]

    # Recommendation history from saved plans and recorded actions
    rec_counts: Counter[str] = Counter()
    rec_titles: dict[str, str] = {}
    latest_action_status: dict[str, ActionStatus] = {}

    for plan_item in in_window_plans:
        raw_actions = plan_item.plan_snapshot.get("actions")
        if isinstance(raw_actions, list):
            for act in raw_actions:
                if isinstance(act, dict) and act.get("id"):
                    aid = str(act["id"])
                    rec_counts[aid] += 1
                    rec_titles[aid] = str(act.get("title") or aid)

    status_counts: Counter[str] = Counter()
    for act_event in sorted(in_window_actions, key=lambda a: a.status_updated_at):
        status_counts[act_event.status] += 1
        latest_action_status[act_event.action_id] = act_event.status
        rec_titles.setdefault(act_event.action_id, act_event.title_snapshot)
        if act_event.action_id not in rec_counts:
            rec_counts[act_event.action_id] += 1

    total_events = len(in_window_actions)
    completed_count = status_counts["completed"]
    completion_rate = round((completed_count / total_events) * 100.0, 1) if total_events > 0 else None

    action_completion = ActionCompletionSummary(
        total_events=total_events,
        saved=status_counts["saved"],
        started=status_counts["started"],
        completed=completed_count,
        not_feasible=status_counts["not_feasible"],
        dismissed=status_counts["dismissed"],
        completion_rate_percent=completion_rate,
    )

    recommendation_history = [
        RecommendationSummaryItem(
            action_id=aid,
            title=rec_titles.get(aid, aid),
            count=cnt,
            latest_status=latest_action_status.get(aid),
        )
        for aid, cnt in rec_counts.most_common(10)
    ]

    limitations = [
        "Report metrics reflect only checks, plans, and actions explicitly saved to your account.",
        "Saved model forecasts (such as CAMS Global ~45 km grid) are not ground-station observations or official Indian CPCB AQI.",
        "Missing days or omitted pollutants are never filled with zero or synthetic averages.",
    ]

    return HistoryReportResponse(
        report_kind=report_kind,
        period_start=period_start,
        period_end=period_end,
        timezone=tz_info.key,
        generated_at=ref_utc,
        coverage=coverage,
        source_breakdown=source_breakdown,
        pollutant_trends=pollutant_trends,
        timeline=timeline[:100],
        saved_plans_count=len(in_window_plans),
        recommendation_history=recommendation_history,
        action_completion=action_completion,
        limitations=limitations,
    )


class ReportService:
    """Orchestrates fetching user history via RLS-scoped store and running deterministic reports."""

    def __init__(self, store: SupabaseUserDataStore) -> None:
        self._store = store

    async def _fetch_window_records(
        self,
        session: AuthenticatedSession,
        *,
        days: int,
        tz_name: str,
        now_utc: datetime | None = None,
        request_id: str | None = None,
    ) -> tuple[list[AirCheckHistoryItem], list[PlanHistoryItem], list[ActionHistoryItem]]:
        tz_info = _resolve_timezone(tz_name)
        ref_utc = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
        period_end = ref_utc.astimezone(tz_info).date()
        period_start = period_end - timedelta(days=days - 1)
        since_utc = datetime.combine(period_start, time.min, tzinfo=tz_info).astimezone(timezone.utc)
        until_utc = datetime.combine(period_end, time.max, tzinfo=tz_info).astimezone(timezone.utc)

        checks: list[AirCheckHistoryItem] = []
        for page in range(_MAX_REPORT_PAGES):
            res = await self._store.list_air_checks(
                session,
                page=page,
                page_size=_REPORT_PAGE_SIZE,
                since=since_utc,
                until=until_utc,
                request_id=request_id,
            )
            checks.extend(res.items)
            if not res.has_more:
                break

        plans: list[PlanHistoryItem] = []
        for page in range(_MAX_REPORT_PAGES):
            res = await self._store.list_plans(
                session,
                page=page,
                page_size=_REPORT_PAGE_SIZE,
                since=since_utc,
                until=until_utc,
                request_id=request_id,
            )
            plans.extend(res.items)
            if not res.has_more:
                break

        actions: list[ActionHistoryItem] = []
        for page in range(_MAX_REPORT_PAGES):
            res = await self._store.list_actions(
                session,
                page=page,
                page_size=_REPORT_PAGE_SIZE,
                since=since_utc,
                until=until_utc,
                request_id=request_id,
            )
            actions.extend(res.items)
            if not res.has_more:
                break

        return checks, plans, actions

    async def get_history_report(
        self,
        session: AuthenticatedSession,
        *,
        days: int,
        tz_name: str = "Asia/Kolkata",
        report_kind: Literal["daily", "weekly", "monthly", "custom"] = "custom",
        request_id: str | None = None,
    ) -> HistoryReportResponse:
        checks, plans, actions = await self._fetch_window_records(
            session,
            days=days,
            tz_name=tz_name,
            request_id=request_id,
        )
        return compute_history_report(
            report_kind=report_kind,
            days=days,
            tz_name=tz_name,
            checks=checks,
            plans=plans,
            actions=actions,
        )

    async def get_trends_report(
        self,
        session: AuthenticatedSession,
        *,
        days: int = 30,
        tz_name: str = "Asia/Kolkata",
        pollutant: PollutantName | None = None,
        request_id: str | None = None,
    ) -> TrendsReportResponse:
        report = await self.get_history_report(
            session,
            days=days,
            tz_name=tz_name,
            report_kind="custom",
            request_id=request_id,
        )
        trends = (
            [t for t in report.pollutant_trends if t.pollutant == pollutant]
            if pollutant is not None
            else report.pollutant_trends
        )
        return TrendsReportResponse(
            period_start=report.period_start,
            period_end=report.period_end,
            timezone=report.timezone,
            generated_at=report.generated_at,
            coverage=report.coverage,
            source_breakdown=report.source_breakdown,
            pollutant_trends=trends,
            limitations=report.limitations,
        )

    async def get_coverage_report(
        self,
        session: AuthenticatedSession,
        *,
        days: int = 30,
        tz_name: str = "Asia/Kolkata",
        request_id: str | None = None,
    ) -> CoverageReportResponse:
        report = await self.get_history_report(
            session,
            days=days,
            tz_name=tz_name,
            report_kind="custom",
            request_id=request_id,
        )
        return CoverageReportResponse(
            period_start=report.period_start,
            period_end=report.period_end,
            timezone=report.timezone,
            generated_at=report.generated_at,
            coverage=report.coverage,
            source_breakdown=report.source_breakdown,
            limitations=report.limitations,
        )
