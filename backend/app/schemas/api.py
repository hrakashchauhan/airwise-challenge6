"""OpenAPI v1.0.0 Pydantic schemas for AIRWISE public and authenticated APIs."""
from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

PollutantName = Literal["pm2_5", "pm10", "no2", "o3", "so2", "co"]
AirRecordType = Literal["observation", "forecast", "model_estimate", "demo"]
ForecastRecordType = Literal["forecast", "model_estimate", "demo"]
PlanRecordType = Literal["observation", "forecast", "model_estimate", "demo", "unknown"]
PlanInputRecordType = Literal["observation", "forecast", "model_estimate", "demo", "unknown"]
QualityStatus = Literal["valid", "stale", "partial", "suspect", "unavailable", "demo"]
DataKind = Literal["station_observation", "model_forecast", "model_estimate", "demo_fixture"]
PersonaType = Literal[
    "resident",
    "student_commuter",
    "outdoor_worker",
    "caregiver",
    "household_cook",
    "older_adult",
]
BudgetPreference = Literal["no_cost", "low_cost", "flexible"]
RoutineActivity = Literal[
    "commute",
    "outdoor_work",
    "school",
    "cooking",
    "exercise",
    "caregiving",
    "home",
]
GoalType = Literal[
    "protect_children",
    "safe_commute",
    "cleaner_cooking",
    "outdoor_fitness",
    "reduce_dust",
    "general_awareness",
]
TimeOfDay = Literal["morning", "midday", "evening", "night"]
EffortLevel = Literal["low", "medium", "high"]
ActionPriority = Literal["high", "medium", "low"]
SourceHealthStatus = Literal["available", "stale", "disabled", "unavailable", "loading", "demo"]
SourceConfiguration = Literal["configured", "missing", "disabled", "unsupported"]
SourceAuthentication = Literal["not_required", "unverified", "verified", "rejected", "missing"]
SourceOutcome = Literal[
    "pending", "data", "empty", "stale_cache", "timeout", "rate_limited",
    "network_error", "provider_error", "disabled",
]
HealthDependencyStatus = Literal["healthy", "degraded", "unavailable", "not_configured", "loading"]
ActionStatus = Literal["saved", "started", "completed", "not_feasible", "dismissed"]
ActionReasonCode = Literal["time", "cost", "access", "work_constraint", "not_relevant", "other"]
TrendDirection = Literal["increasing", "decreasing", "stable", "insufficient_data", "not_comparable"]


def _format_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_finite(
    value: float | None, *, min_val: float | None = None, max_val: float | None = None
) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value):
        raise ValueError("Value must be a finite number.")
    if min_val is not None and value < min_val:
        raise ValueError(f"Value must be >= {min_val}.")
    if max_val is not None and value > max_val:
        raise ValueError(f"Value must be <= {max_val}.")
    return float(value)


class HealthDependency(BaseModel):
    """Sanitized, non-probing dependency state for public health reporting."""

    model_config = ConfigDict(extra="forbid")

    status: HealthDependencyStatus
    note: str


class HealthDependencies(BaseModel):
    """Independent dependency state; liveness does not imply any of these are healthy."""

    model_config = ConfigDict(extra="forbid")

    database: HealthDependency
    authentication: HealthDependency
    providers: HealthDependency


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Retained for backwards compatibility. It only expresses process liveness.
    status: Literal["ok"]
    api_version: str
    liveness: Literal["healthy"]
    readiness: Literal["ready", "degraded"]
    dependencies: HealthDependencies


class LocationInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    display_name: str | None = None

    @field_validator("latitude")
    @classmethod
    def check_lat(cls, v: float) -> float:
        res = _validate_finite(v, min_val=-90.0, max_val=90.0)
        assert res is not None
        return res

    @field_validator("longitude")
    @classmethod
    def check_lon(cls, v: float) -> float:
        res = _validate_finite(v, min_val=-180.0, max_val=180.0)
        assert res is not None
        return res


class SourceMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    source_name: str
    data_kind: DataKind
    model_name: str | None = None
    grid_resolution_km: float | None = None
    time_step_hours: float | None = None
    source_url: str | None = None
    licence_note: str | None = None


class PollutantValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pollutant: PollutantName
    value: float | None
    unit: str | None
    averaging_period: str | None
    valid_time: datetime | None = None
    quality_note: str | None = None

    @field_validator("value")
    @classmethod
    def check_finite_value(cls, v: float | None) -> float | None:
        return _validate_finite(v)

    @field_serializer("valid_time")
    def serialize_valid_time(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class AirSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: LocationInfo
    record_type: AirRecordType
    source: SourceMetadata
    retrieved_at: datetime
    valid_time: datetime | None = None
    pollutants: list[PollutantValue]
    quality_status: QualityStatus = "valid"
    limitations: list[str]

    @field_serializer("retrieved_at", "valid_time")
    def serialize_times(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class ForecastPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid_time: datetime
    pollutants: list[PollutantValue]

    @field_serializer("valid_time")
    def serialize_valid_time(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class ForecastResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_type: ForecastRecordType
    source: SourceMetadata
    retrieved_at: datetime
    quality_status: QualityStatus = "valid"
    points: list[ForecastPoint]
    limitations: list[str]

    @field_serializer("retrieved_at")
    def serialize_retrieved_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class IndoorContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cooking_or_combustion_present: bool = False
    visible_smoke: bool = False
    ventilation_limited: bool = False


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona: PersonaType
    budget_preference: BudgetPreference
    routine: list[RoutineActivity] = Field(default_factory=list)
    indoor_context: IndoorContext | None = None
    # "unknown" represents a user-context-only plan, never an environmental
    # observation or forecast returned by AirSummary.
    air_record_type: PlanInputRecordType | None = None
    pollutants: list[PollutantValue] = Field(default_factory=list)
    quality_status: QualityStatus | None = None
    source_name: str | None = Field(default=None, max_length=160)
    goals: list[GoalType] = Field(default_factory=list)
    time_of_day: TimeOfDay | None = None
    location_label: str | None = Field(default=None, max_length=120)
    # When supplied, the server retrieves the verified forecast for planning;
    # the browser never submits forecast concentrations as trusted inputs.
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("latitude")
    @classmethod
    def check_plan_latitude(cls, value: float | None) -> float | None:
        return _validate_finite(value, min_val=-90.0, max_val=90.0)

    @field_validator("longitude")
    @classmethod
    def check_plan_longitude(cls, value: float | None) -> float | None:
        return _validate_finite(value, min_val=-180.0, max_val=180.0)

    @model_validator(mode="after")
    def require_coordinate_pair(self) -> "PlanRequest":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Both latitude and longitude are required to retrieve a forecast.")
        return self


class PlanAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    why: str
    timing: str
    effort: EffortLevel
    cost_band: BudgetPreference
    evidence_ids: list[str]
    limitations: list[str]
    relevant_pollutant_or_condition: str = "General ambient and indoor air context"
    priority: ActionPriority = "medium"
    data_source_ref: str = "unknown"


class PlanResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str
    rule_version: str
    record_type: PlanRecordType
    actions: list[PlanAction]
    limitations: list[str]


class AssistantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1200)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    persona: str | None = None
    budget_preference: BudgetPreference | None = None

    @field_validator("question")
    @classmethod
    def check_question_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Question must not be blank.")
        return cleaned

    @field_validator("latitude")
    @classmethod
    def check_lat(cls, v: float) -> float:
        res = _validate_finite(v, min_val=-90.0, max_val=90.0)
        assert res is not None
        return res

    @field_validator("longitude")
    @classmethod
    def check_lon(cls, v: float) -> float:
        res = _validate_finite(v, min_val=-180.0, max_val=180.0)
        assert res is not None
        return res


class AssistantResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    evidence_ids: list[str]
    limitations: list[str]
    ai_enabled: bool
    fallback_reason: str | None = None


class SourceStatusItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    status: SourceHealthStatus
    last_success_at: datetime | None = None
    note: str | None = None
    configuration: SourceConfiguration | None = None
    authentication: SourceAuthentication | None = None
    outcome: SourceOutcome | None = None

    @field_serializer("last_success_at")
    def serialize_last_success_at(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class SourceStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sources: list[SourceStatusItem]


# ==============================================================================
# Authenticated /api/v1/me/* Schemas (owner identity strictly derived from JWT)
# ==============================================================================


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    display_name: str | None = None
    locale: Literal["en", "hi"] = "en"
    onboarding_completed: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_serializer("created_at", "updated_at")
    def serialize_dt(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class UserProfileCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=80)
    locale: Literal["en", "hi"] = "en"
    onboarding_completed: bool = False


class UserProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=80)
    locale: Literal["en", "hi"] | None = None
    onboarding_completed: bool | None = None


class UserPreferencesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    persona: PersonaType
    budget_preference: BudgetPreference
    routine: list[RoutineActivity] = Field(default_factory=list)
    goals: list[GoalType] = Field(default_factory=list)
    history_enabled: bool = False
    updated_at: datetime | None = None

    @field_serializer("updated_at")
    def serialize_updated_at(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class UserPreferencesUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona: PersonaType
    budget_preference: BudgetPreference
    routine: list[RoutineActivity] = Field(default_factory=list)
    goals: list[GoalType] = Field(default_factory=list)
    history_enabled: bool = True


class SavedLocationSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str = Field(min_length=1, max_length=120)
    state: str = Field(min_length=1, max_length=120)
    latitude_rounded: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude_rounded: float | None = Field(default=None, ge=-180.0, le=180.0)


class SaveAirCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: SavedLocationSnapshot
    summary: AirSummary


class ImportedDeviceCheckItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str = Field(min_length=1, max_length=120)
    saved_at: datetime
    mode: Literal["demo", "live"] = "demo"
    actions: list[str] = Field(default_factory=list, max_length=20)


class ImportAirChecksRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ImportedDeviceCheckItem] = Field(min_length=1, max_length=50)


class ImportAirChecksResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    imported_count: int


class AirCheckHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    saved_at: datetime
    location_snapshot: dict[str, Any]
    data_snapshot: dict[str, Any]
    snapshot_schema_version: str = "1"

    @field_serializer("saved_at")
    def serialize_saved_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class AirCheckListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AirCheckHistoryItem]
    page: int
    page_size: int
    has_more: bool


class DeleteResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deleted: bool
    id: str | None = None
    deleted_count: int | None = None


class SavePlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: SavedLocationSnapshot
    plan: PlanResponse


class PlanHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    saved_at: datetime
    location_snapshot: dict[str, Any]
    plan_snapshot: dict[str, Any]
    snapshot_schema_version: str = "1"

    @field_serializer("saved_at")
    def serialize_saved_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class PlanListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[PlanHistoryItem]
    page: int
    page_size: int
    has_more: bool


class RecordActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str = Field(min_length=1, max_length=120)
    rule_id: str = Field(min_length=1, max_length=120)
    rule_version: str = Field(min_length=1, max_length=40)
    title_snapshot: str = Field(min_length=1, max_length=180)
    status: ActionStatus = "saved"
    reason_code: ActionReasonCode | None = None


class UpdateActionStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ActionStatus
    reason_code: ActionReasonCode | None = None


class ActionHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    action_id: str
    rule_id: str
    rule_version: str
    title_snapshot: str
    status: ActionStatus
    reason_code: ActionReasonCode | None = None
    created_at: datetime | None = None
    status_updated_at: datetime

    @field_serializer("created_at", "status_updated_at")
    def serialize_dt(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class ActionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ActionHistoryItem]
    page: int
    page_size: int
    has_more: bool


class SourceBreakdownItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_type: str
    provider: str
    count: int


class PollutantTrendReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pollutant: PollutantName
    status: Literal["comparable", "insufficient_data", "mixed_incompatible", "missing"]
    comparable: bool
    unit: str | None = None
    record_type: str | None = None
    provider: str | None = None
    sample_count: int
    earliest_value: float | None = None
    latest_value: float | None = None
    average_value: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    delta: float | None = None
    trend_direction: TrendDirection
    note: str | None = None


class ActionCompletionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_events: int
    saved: int
    started: int
    completed: int
    not_feasible: int
    dismissed: int
    completion_rate_percent: float | None = None


class RecommendationSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    title: str
    count: int
    latest_status: ActionStatus | None = None


class TimelineCheckSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    saved_at: datetime
    local_date: str
    city: str
    record_type: str
    provider: str
    quality_status: str | None = None
    pm2_5: float | None = None
    pm2_5_unit: str | None = None

    @field_serializer("saved_at")
    def serialize_saved_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class CoverageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days_requested: int
    days_with_checks: int
    days_with_live_checks: int
    missing_days_count: int
    coverage_percent: float
    total_checks: int
    live_checks: int
    demo_checks: int
    imported_checks: int
    low_data: bool
    low_data_guidance: str | None = None
    missing_data_warnings: list[str] = Field(default_factory=list)


class HistoryReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_kind: Literal["daily", "weekly", "monthly", "custom"]
    period_start: date
    period_end: date
    timezone: str
    generated_at: datetime
    coverage: CoverageSummary
    source_breakdown: list[SourceBreakdownItem]
    pollutant_trends: list[PollutantTrendReport]
    timeline: list[TimelineCheckSummary]
    saved_plans_count: int
    recommendation_history: list[RecommendationSummaryItem]
    action_completion: ActionCompletionSummary
    limitations: list[str]

    @field_serializer("generated_at")
    def serialize_generated_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class TrendsReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_start: date
    period_end: date
    timezone: str
    generated_at: datetime
    coverage: CoverageSummary
    source_breakdown: list[SourceBreakdownItem]
    pollutant_trends: list[PollutantTrendReport]
    limitations: list[str]

    @field_serializer("generated_at")
    def serialize_generated_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class CoverageReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_start: date
    period_end: date
    timezone: str
    generated_at: datetime
    coverage: CoverageSummary
    source_breakdown: list[SourceBreakdownItem]
    limitations: list[str]

    @field_serializer("generated_at")
    def serialize_generated_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class AiUsageStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usage_date_utc: date
    used_today: int
    daily_limit: int
    remaining_today: int
    reset_at_utc: datetime
    per_minute_limit: int
    ai_configured: bool

    @field_serializer("reset_at_utc")
    def serialize_reset_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


# ---------------------------------------------------------------------------
# AIRWISE v7 Multi-Source, Geospatial Map, Saved Places & Webhook Schemas
# ---------------------------------------------------------------------------

MapProviderKind = Literal["cpcb_ogd", "openaq_v3", "open_meteo_cams", "open_meteo_weather", "nasa_firms"]
GeoSourceKind = Literal[
    "ground_observation",
    "reported_official_aqi",
    "model_forecast",
    "weather_context",
    "satellite_detection",
    "spatial_context",
]


class MapTileConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["osm_standard", "carto_positron", "custom"]
    tile_url: str
    style_url: str | None = None
    attribution: str
    geocoder_provider: Literal["nominatim", "local_index"]
    geocoder_attribution: str


class MapLayerDescriptor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    layer_id: str
    label: str
    source_kind: GeoSourceKind
    default_enabled: bool
    available: bool
    attribution: str
    note: str | None = None


class MapConfigResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    basemap: MapTileConfig
    default_center: LocationInfo
    default_zoom: int
    layers: list[MapLayerDescriptor]


class MapStationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_id: str
    name: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    provider: Literal["cpcb_ogd", "openaq_v3"]
    agency: str
    source_kind: Literal["ground_observation"] = "ground_observation"
    country: str | None = None
    city: str | None = None
    state: str | None = None
    is_monitor: bool = True
    observed_at: datetime | None = None
    freshness: str
    reported_official_aqi: int | None = None
    computed_cpcb_aqi: int | None = None
    cpcb_category: str | None = None
    aqi_methodology_note: str | None = None
    dominant_pollutant: str | None = None
    pollutants: list[PollutantValue] = Field(default_factory=list)
    source_url: str

    @field_serializer("observed_at")
    def serialize_observed_at(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class MapClusterItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    station_count: int = Field(ge=1)
    providers: list[str]
    sample_names: list[str]


class MapStationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bbox: list[float]
    zoom: int
    clustered: bool
    clusters: list[MapClusterItem]
    stations: list[MapStationItem]
    stale: bool
    sources_queried: list[str]
    limitations: list[str]


class StationDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station: MapStationItem
    methodology: str
    provenance_note: str
    limitations: list[str]


class StationSeriesPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observed_at: datetime
    value: float
    unit: str
    parameter: str
    averaging_period: str
    sensor_id: int | None = None

    @field_serializer("observed_at")
    def serialize_obs_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class StationObservationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_id: str
    provider: Literal["cpcb_ogd", "openaq_v3"]
    source_kind: Literal["ground_observation"] = "ground_observation"
    parameter: str
    unit: str
    averaging_period: str
    points: list[StationSeriesPoint]
    attribution: str
    limitations: list[str]


class WeatherContextSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: datetime
    temperature_2m_c: float | None = None
    relative_humidity_2m_pct: float | None = None
    precipitation_mm: float | None = None
    wind_speed_10m_kmh: float | None = None
    wind_direction_10m_deg: float | None = None

    @field_serializer("timestamp")
    def serialize_ts(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class WeatherContextResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: LocationInfo
    source_kind: Literal["weather_context"] = "weather_context"
    provider: str
    attribution: str
    retrieved_at: datetime
    freshness: str
    stale: bool
    current: WeatherContextSnapshot | None
    hourly: list[WeatherContextSnapshot]
    limitations: list[str]

    @field_serializer("retrieved_at")
    def serialize_retrieved_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class FireHotspotItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hotspot_id: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    acquired_at: datetime
    satellite: str
    instrument: str
    confidence: str
    frp_mw: float | None = None
    daynight: str | None = None
    source_kind: Literal["satellite_detection"] = "satellite_detection"
    freshness: str

    @field_serializer("acquired_at")
    def serialize_acquired_at(self, dt: datetime) -> str:
        formatted = _format_utc(dt)
        assert formatted is not None
        return formatted


class FireHotspotsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bbox: list[float]
    days: int
    hotspots: list[FireHotspotItem]
    source_kind: Literal["satellite_detection"] = "satellite_detection"
    attribution: str
    stale: bool
    advisory_note: str
    limitations: list[str]


class BoundaryCoverageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    country_code: str | None = None
    admin_levels: list[str]
    attribution: str
    license: str
    limitations: list[str]


class MapContextResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bbox: list[float]
    weather: WeatherContextResponse | None = None
    fires: FireHotspotsResponse | None = None
    boundaries: BoundaryCoverageSummary
    limitations: list[str]


class CoverageAreaResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: LocationInfo
    nearest_stations_count: int
    providers_available: list[str]
    has_official_cpcb: bool
    has_openaq: bool
    has_forecast_grid: bool
    has_weather_context: bool
    has_fire_hotspots: bool
    boundary_metadata: BoundaryCoverageSummary
    limitations: list[str]


class PlaceSearchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str
    short_name: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    country_code: str | None = None
    admin_area: str | None = None
    provider: str
    attribution: str
    source_kind: Literal["spatial_context"] = "spatial_context"


class PlaceSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    results: list[PlaceSearchItem]
    attribution: str
    limitations: list[str]


class CurrentAirQualityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: LocationInfo
    ground_observations: list[MapStationItem]
    nearest_station: MapStationItem | None = None
    computed_cpcb_aqi: int | None = None
    cpcb_category: str | None = None
    cpcb_eligibility_reason: str
    model_forecast_context: AirSummary | None = None
    weather_context: WeatherContextSnapshot | None = None
    sources_used: list[str]
    limitations: list[str]


class SavedPlaceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    label: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    admin_area: str | None = None
    country_code: str | None = None
    notes: str | None = None
    created_at: datetime | None = None

    @field_serializer("created_at")
    def serialize_created_at(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class SavedPlaceListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SavedPlaceItem]
    total: int


class CreateSavedPlaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=80)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    admin_area: str | None = Field(default=None, max_length=120)
    country_code: str | None = Field(default=None, max_length=8)
    notes: str | None = Field(default=None, max_length=240)

    @field_validator("latitude")
    @classmethod
    def check_place_lat(cls, v: float) -> float:
        res = _validate_finite(v, min_val=-90.0, max_val=90.0)
        assert res is not None
        return res

    @field_validator("longitude")
    @classmethod
    def check_place_lon(cls, v: float) -> float:
        res = _validate_finite(v, min_val=-180.0, max_val=180.0)
        assert res is not None
        return res


class AccountDeleteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deleted: bool
    user_id: str
    provider: str
    deleted_tables: list[str]
    clerk_deleted: bool


class ClerkWebhookResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    received: bool
    event_id: str
    event_type: str
    duplicate: bool
    action_taken: str

