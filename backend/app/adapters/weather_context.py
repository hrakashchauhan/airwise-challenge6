"""Provider-neutral internal representation of weather context."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class WeatherContextPoint:
    timestamp: datetime
    temperature_2m_c: float | None
    relative_humidity_2m_pct: float | None
    precipitation_mm: float | None
    wind_speed_10m_kmh: float | None
    wind_direction_10m_deg: float | None


@dataclass(frozen=True)
class WeatherContextDataset:
    latitude: float
    longitude: float
    retrieved_at: datetime
    source_kind: str
    provider: str
    attribution: str
    freshness: str
    current: WeatherContextPoint | None
    hourly: list[WeatherContextPoint]
    display_name: str | None = None
    limitations: list[str] = field(default_factory=list)
