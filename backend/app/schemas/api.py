"""Frozen OpenAPI v1.0.0 Pydantic schemas for AIRWISE Challenge 6."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

PollutantName = Literal["pm2_5", "pm10", "no2", "o3", "so2", "co"]
AirRecordType = Literal["observation", "forecast", "model_estimate", "demo"]
ForecastRecordType = Literal["forecast", "model_estimate", "demo"]
PlanRecordType = Literal["observation", "forecast", "model_estimate", "demo", "unknown"]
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
EffortLevel = Literal["low", "medium", "high"]
SourceHealthStatus = Literal["available", "stale", "disabled", "unavailable", "demo"]


def _format_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_finite(value: float | None, *, min_val: float | None = None, max_val: float | None = None) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value):
        raise ValueError("Value must be a finite number.")
    if min_val is not None and value < min_val:
        raise ValueError(f"Value must be >= {min_val}.")
    if max_val is not None and value > max_val:
        raise ValueError(f"Value must be <= {max_val}.")
    return float(value)


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"]
    api_version: str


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
    air_record_type: AirRecordType | None = None
    pollutants: list[PollutantValue] = Field(default_factory=list)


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


class SourceStatusItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    status: SourceHealthStatus
    last_success_at: datetime | None = None
    note: str | None = None

    @field_serializer("last_success_at")
    def serialize_last_success_at(self, dt: datetime | None) -> str | None:
        return _format_utc(dt)


class SourceStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sources: list[SourceStatusItem]
