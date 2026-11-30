"""Open-Meteo Air Quality API (CAMS Global) forecast adapter."""
from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.data.city_presets import resolve_coarse_display_name
from app.logging_utils import emit_event
from app.schemas.api import (
    AirSummary,
    ForecastPoint,
    ForecastResponse,
    LocationInfo,
    PollutantName,
    PollutantValue,
    QualityStatus,
    SourceMetadata,
)

OPEN_METEO_AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
_OPEN_METEO_HOSTS = {"air-quality-api.open-meteo.com", "customer-api.open-meteo.com"}
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024

_POLLUTANT_FIELD_MAP: tuple[tuple[str, PollutantName], ...] = (
    ("pm2_5", "pm2_5"),
    ("pm10", "pm10"),
    ("nitrogen_dioxide", "no2"),
    ("ozone", "o3"),
    ("sulphur_dioxide", "so2"),
    ("carbon_monoxide", "co"),
)


class UpstreamAdapterError(Exception):
    """Raised when an upstream environmental source fails or returns invalid data."""

    def __init__(self, code: str, message: str, *, is_timeout: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.is_timeout = is_timeout


@dataclass(frozen=True)
class ParsedCamsDataset:
    source: SourceMetadata
    retrieved_at: datetime
    points: list[ForecastPoint]
    had_suspect_values: bool


def _cams_source_metadata() -> SourceMetadata:
    return SourceMetadata(
        provider="open_meteo_cams",
        source_name="Open-Meteo Air Quality API (CAMS Global)",
        data_kind="model_forecast",
        model_name="CAMS Global",
        grid_resolution_km=45.0,
        time_step_hours=3.0,
        source_url="https://open-meteo.com/en/docs/air-quality-api",
        licence_note="Open-Meteo non-commercial / Copernicus CAMS attribution required; verify terms for commercial/production use.",
    )


def _cams_limitations(extra: str | None = None) -> list[str]:
    notes = [
        "Modelled forecast from CAMS Global (~0.4 degree / ~45 km grid, 3-hourly base runs), NOT a ground-station observation or official Indian CPCB AQI.",
        "Coarse regional model output cannot capture street-level, roadside, or indoor air concentrations.",
    ]
    if extra:
        notes.append(extra)
    return notes


def _parse_utc_timestamp(raw_ts: Any) -> datetime:
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        raise UpstreamAdapterError("SOURCE_PAYLOAD_REJECTED", "Upstream timestamp is missing or not a string.")
    text = raw_ts.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise UpstreamAdapterError("SOURCE_PAYLOAD_REJECTED", "Upstream timestamp is not valid ISO-8601.") from exc
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_allowed_open_meteo_endpoint(endpoint_url: str, *, expected_path: str) -> bool:
    """Allow only documented HTTPS Open-Meteo air-quality product hosts/paths."""
    try:
        parsed = urlsplit(endpoint_url)
        return (
            parsed.scheme == "https"
            and parsed.hostname in _OPEN_METEO_HOSTS
            and parsed.port is None
            and parsed.path.rstrip("/") == expected_path
            and not parsed.username
            and not parsed.password
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def _has_micrograms_per_cubic_meter(unit: str | None) -> bool:
    if not isinstance(unit, str):
        return False
    normalized = unit.strip().lower().replace("µ", "u").replace("μ", "u").replace("³", "3")
    normalized = normalized.replace(" ", "")
    return normalized in {"ug/m3", "ug/m^3"}
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


_POLLUTANT_MAX_UG_M3: dict[PollutantName, float] = {
    "pm2_5": 5000.0,
    "pm10": 10000.0,
    "no2": 5000.0,
    "o3": 5000.0,
    "so2": 5000.0,
    "co": 100000.0,
}


def _parse_pollutant_number(raw_val: Any, pollutant: PollutantName | None = None) -> tuple[float | None, str | None, bool]:
    """Validate an upstream numeric pollutant concentration without converting None to 0."""
    if raw_val is None:
        return None, "Pollutant value not provided by upstream model for this interval.", False
    if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
        return None, "Upstream value invalid (non-numeric); omitted.", True
    val = float(raw_val)
    max_allowed = _POLLUTANT_MAX_UG_M3.get(pollutant, 100000.0) if pollutant else 100000.0
    if not math.isfinite(val) or val < 0.0 or val > max_allowed:
        return None, "Upstream value invalid or out of physical range; omitted.", True
    return round(val, 2), None, False


class OpenMeteoCamsAdapter:
    """Adapter for Open-Meteo Air Quality API backed by CAMS Global forecasts."""

    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        logger: logging.Logger,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        retry_base_delay_seconds: float = 0.25,
        endpoint_url: str = OPEN_METEO_AIR_QUALITY_URL,
    ) -> None:
        self._client = client
        self._logger = logger
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay = retry_base_delay_seconds
        self._endpoint_url = (endpoint_url or "").strip()

    async def fetch_dataset(self, latitude: float, longitude: float, *, request_id: str | None = None) -> ParsedCamsDataset:
        """Fetch and strictly validate hourly CAMS Global forecast points from Open-Meteo."""
        if not _is_allowed_open_meteo_endpoint(self._endpoint_url, expected_path="/v1/air-quality"):
            raise UpstreamAdapterError(
                "OPEN_METEO_ENDPOINT_INVALID",
                "Open-Meteo air-quality endpoint must use an official HTTPS host and the documented path.",
            )
        params = {
            "latitude": f"{latitude:.4f}",
            "longitude": f"{longitude:.4f}",
            "hourly": ",".join(api_key for api_key, _ in _POLLUTANT_FIELD_MAP),
            "timezone": "UTC",
            "forecast_days": 3,
        }

        emit_event(
            self._logger,
            logging.INFO,
            "source_fetch_started",
            request_id=request_id,
            dependency="open_meteo_cams",
        )

        last_exc: UpstreamAdapterError | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.get(
                    self._endpoint_url,
                    params=params,
                    timeout=self._timeout,
                )
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise UpstreamAdapterError(
                        "UPSTREAM_TRANSIENT_ERROR",
                        f"Upstream returned transient status {response.status_code}.",
                    )
                if response.status_code != 200:
                    raise UpstreamAdapterError(
                        "UPSTREAM_HTTP_ERROR",
                        f"Upstream returned status {response.status_code}.",
                    )
                content_length = response.headers.get("Content-Length")
                if content_length and content_length.isdigit() and int(content_length) > _MAX_RESPONSE_BYTES:
                    raise UpstreamAdapterError("SOURCE_PAYLOAD_REJECTED", "Upstream air-quality response exceeded the size limit.")
                if len(response.content) > _MAX_RESPONSE_BYTES:
                    raise UpstreamAdapterError("SOURCE_PAYLOAD_REJECTED", "Upstream air-quality response exceeded the size limit.")
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise UpstreamAdapterError(
                        "SOURCE_PAYLOAD_REJECTED",
                        "Upstream returned malformed JSON.",
                    ) from exc

                parsed = self._parse_payload(payload)
                emit_event(
                    self._logger,
                    logging.INFO,
                    "source_fetch_succeeded",
                    request_id=request_id,
                    dependency="open_meteo_cams",
                    retry_count=attempt,
                    source_status="available",
                )
                return parsed
            except httpx.TimeoutException:
                last_exc = UpstreamAdapterError(
                    "UPSTREAM_TIMEOUT",
                    "Upstream air-quality request timed out.",
                    is_timeout=True,
                )
                emit_event(
                    self._logger,
                    logging.WARNING,
                    "dependency_timeout",
                    request_id=request_id,
                    dependency="open_meteo_cams",
                    retry_count=attempt,
                    error_code="UPSTREAM_TIMEOUT",
                )
            except httpx.RequestError as exc:
                last_exc = UpstreamAdapterError(
                    "UPSTREAM_NETWORK_ERROR",
                    "Network error while contacting upstream air-quality service.",
                )
                emit_event(
                    self._logger,
                    logging.WARNING,
                    "source_fetch_failed",
                    request_id=request_id,
                    dependency="open_meteo_cams",
                    retry_count=attempt,
                    error_code="UPSTREAM_NETWORK_ERROR",
                    error_class=type(exc).__name__,
                )
            except UpstreamAdapterError as exc:
                last_exc = exc
                if exc.code in {"SOURCE_PAYLOAD_REJECTED", "UPSTREAM_HTTP_ERROR"}:
                    emit_event(
                        self._logger,
                        logging.WARNING,
                        "source_payload_rejected" if exc.code == "SOURCE_PAYLOAD_REJECTED" else "source_fetch_failed",
                        request_id=request_id,
                        dependency="open_meteo_cams",
                        retry_count=attempt,
                        error_code=exc.code,
                    )
                    raise
                emit_event(
                    self._logger,
                    logging.WARNING,
                    "source_fetch_failed",
                    request_id=request_id,
                    dependency="open_meteo_cams",
                    retry_count=attempt,
                    error_code=exc.code,
                )

            if attempt < self._max_retries and self._retry_base_delay > 0:
                await asyncio.sleep(self._retry_base_delay * (2**attempt))

        assert last_exc is not None
        raise last_exc

    def _parse_payload(self, payload: Any) -> ParsedCamsDataset:
        if not isinstance(payload, dict):
            raise UpstreamAdapterError("SOURCE_PAYLOAD_REJECTED", "Upstream payload root must be a JSON object.")
        hourly = payload.get("hourly")
        hourly_units = payload.get("hourly_units")
        if not isinstance(hourly, dict) or not isinstance(hourly_units, dict):
            raise UpstreamAdapterError("SOURCE_PAYLOAD_REJECTED", "Upstream payload missing hourly or hourly_units object.")

        times = hourly.get("time")
        if not isinstance(times, list) or not times:
            raise UpstreamAdapterError("SOURCE_PAYLOAD_REJECTED", "Upstream payload missing non-empty hourly.time array.")

        retrieved_at = datetime.now(timezone.utc)
        had_suspect_values = False
        points: list[ForecastPoint] = []

        for idx, raw_time in enumerate(times):
            valid_time = _parse_utc_timestamp(raw_time)
            pollutants: list[PollutantValue] = []
            for api_key, schema_name in _POLLUTANT_FIELD_MAP:
                series = hourly.get(api_key)
                unit_raw = hourly_units.get(api_key)
                unit = str(unit_raw) if isinstance(unit_raw, str) and unit_raw.strip() else None

                if not _has_micrograms_per_cubic_meter(unit):
                    val, note, suspect = None, "Upstream pollutant unit missing or unsupported; value omitted.", True
                elif not isinstance(series, list) or idx >= len(series):
                    val, note, suspect = None, "Pollutant series missing or shorter than hourly.time.", False
                else:
                    val, note, suspect = _parse_pollutant_number(series[idx], schema_name)

                if suspect:
                    had_suspect_values = True

                pollutants.append(
                    PollutantValue(
                        pollutant=schema_name,
                        value=val,
                        unit=unit,
                        averaging_period="1h_model_step",
                        valid_time=valid_time,
                        quality_note=note,
                    )
                )
            points.append(ForecastPoint(valid_time=valid_time, pollutants=pollutants))

        return ParsedCamsDataset(
            source=_cams_source_metadata(),
            retrieved_at=retrieved_at,
            points=points,
            had_suspect_values=had_suspect_values,
        )

    @staticmethod
    def _select_current_point(points: list[ForecastPoint], now_utc: datetime) -> ForecastPoint:
        current_floor = now_utc - timedelta(hours=1)
        for point in points:
            if point.valid_time >= current_floor:
                return point
        return points[-1]

    @staticmethod
    def _compute_quality_status(pollutants: list[PollutantValue], *, had_suspect_values: bool) -> QualityStatus:
        non_null_count = sum(1 for item in pollutants if item.value is not None)
        if non_null_count == 0:
            return "unavailable"
        if had_suspect_values:
            return "suspect"
        if non_null_count < len(pollutants):
            return "partial"
        return "valid"

    def to_summary(self, dataset: ParsedCamsDataset, latitude: float, longitude: float) -> AirSummary:
        now_utc = datetime.now(timezone.utc)
        point = self._select_current_point(dataset.points, now_utc)
        point_suspect = any(
            p.quality_note is not None and "invalid" in p.quality_note.lower()
            for p in point.pollutants
        )
        quality_status = self._compute_quality_status(
            point.pollutants,
            had_suspect_values=point_suspect or dataset.had_suspect_values,
        )
        extra_note = None
        if quality_status == "partial":
            extra_note = "Some pollutants are missing (null) for this model interval and are not substituted with zero."
        elif quality_status == "suspect":
            extra_note = "One or more invalid or negative upstream values were omitted (null)."
        elif quality_status == "unavailable":
            extra_note = "No valid numeric pollutant concentrations were available in this upstream interval."

        return AirSummary(
            location=LocationInfo(
                latitude=round(latitude, 4),
                longitude=round(longitude, 4),
                display_name=resolve_coarse_display_name(latitude, longitude),
            ),
            record_type="forecast",
            source=dataset.source,
            retrieved_at=dataset.retrieved_at,
            valid_time=point.valid_time,
            pollutants=point.pollutants,
            quality_status=quality_status,
            limitations=_cams_limitations(extra_note),
        )

    def to_forecast(self, dataset: ParsedCamsDataset, *, hours: int) -> ForecastResponse:
        now_utc = datetime.now(timezone.utc)
        current_floor = now_utc - timedelta(hours=1)
        upcoming = [pt for pt in dataset.points if pt.valid_time >= current_floor]
        selected = upcoming[:hours]
        selected_had_suspect_values = any(
            pollutant.quality_note
            and any(marker in pollutant.quality_note.lower() for marker in ("invalid", "unsupported"))
            for point in selected
            for pollutant in point.pollutants
        )
        valid_count = sum(1 for point in selected for pollutant in point.pollutants if pollutant.value is not None)
        total_count = sum(len(point.pollutants) for point in selected)
        if valid_count == 0:
            quality_status: QualityStatus = "unavailable"
        elif selected_had_suspect_values:
            quality_status = "suspect"
        elif valid_count < total_count:
            quality_status = "partial"
        else:
            quality_status = "valid"
        extra = (
            "One or more invalid or negative upstream values were omitted (null)."
            if selected_had_suspect_values
            else ("Some model pollutant intervals were missing and are not treated as zero." if quality_status == "partial" else None)
        )
        if not selected:
            extra = "CAMS returned no current or upcoming model intervals; no historical value is presented as a future forecast."
        return ForecastResponse(
            record_type="forecast",
            source=dataset.source,
            retrieved_at=dataset.retrieved_at,
            quality_status=quality_status,
            points=selected,
            limitations=_cams_limitations(extra),
        )
