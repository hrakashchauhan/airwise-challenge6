"""Official Indian CPCB National AQI (2014 NAQI) calculation and status verifier."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Sequence

AqiStatus = Literal[
    "reported_official",
    "calculated_cpcb_method",
    "provider_specific_index",
    "not_available",
]
CpcbCategory = Literal[
    "Good",
    "Satisfactory",
    "Moderately polluted",
    "Poor",
    "Very Poor",
    "Severe",
]

# Official CPCB National Air Quality Index (NAQI) 2014 breakpoint table.
# Source: CPCB "National Air Quality Index" (CUPS/82/2014-15) and How_AQI_Calculated.pdf.
# Units: CO in mg/m3 (8h avg); all other 7 pollutants in ug/m3 (24h avg, except O3 8h avg).
_CPCB_BREAKPOINTS: dict[str, list[tuple[float, float, int, int]]] = {
    "pm2_5": [
        (0.0, 30.0, 0, 50),
        (30.0, 60.0, 51, 100),
        (60.0, 90.0, 101, 200),
        (90.0, 120.0, 201, 300),
        (120.0, 250.0, 301, 400),
        (250.0, 500.0, 401, 500),
    ],
    "pm10": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 250.0, 101, 200),
        (250.0, 350.0, 201, 300),
        (350.0, 430.0, 301, 400),
        (430.0, 600.0, 401, 500),
    ],
    "no2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 180.0, 101, 200),
        (180.0, 280.0, 201, 300),
        (280.0, 400.0, 301, 400),
        (400.0, 800.0, 401, 500),
    ],
    "o3": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 168.0, 101, 200),
        (168.0, 208.0, 201, 300),
        (208.0, 748.0, 301, 400),
        (748.0, 1000.0, 401, 500),
    ],
    "co": [
        (0.0, 1.0, 0, 50),
        (1.0, 2.0, 51, 100),
        (2.0, 10.0, 101, 200),
        (10.0, 17.0, 201, 300),
        (17.0, 34.0, 301, 400),
        (34.0, 50.0, 401, 500),
    ],
    "so2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 380.0, 101, 200),
        (380.0, 800.0, 201, 300),
        (800.0, 1600.0, 301, 400),
        (1600.0, 2400.0, 401, 500),
    ],
    "nh3": [
        (0.0, 200.0, 0, 50),
        (200.0, 400.0, 51, 100),
        (400.0, 800.0, 101, 200),
        (800.0, 1200.0, 201, 300),
        (1200.0, 1800.0, 301, 400),
        (1800.0, 2400.0, 401, 500),
    ],
    "pb": [
        (0.0, 0.5, 0, 50),
        (0.5, 1.0, 51, 100),
        (1.0, 2.0, 101, 200),
        (2.0, 3.0, 201, 300),
        (3.0, 3.5, 301, 400),
        (3.5, 5.0, 401, 500),
    ],
}

_REQUIRED_AVERAGING_HOURS: dict[str, int] = {
    "pm2_5": 24,
    "pm10": 24,
    "no2": 24,
    "so2": 24,
    "nh3": 24,
    "pb": 24,
    "co": 8,
    "o3": 8,
}

_MIN_OBSERVATION_HOURS = 16
_MIN_QUALIFYING_POLLUTANTS = 3

_UG_M3_ALIASES = frozenset({"ug/m3", "µg/m³", "μg/m³", "ug/m^3", "mcg/m3"})
_MG_M3_ALIASES = frozenset({"mg/m3", "mg/m³", "mg/m^3"})


@dataclass(frozen=True)
class PollutantAggregateInput:
    """Single station pollutant rolling average input for CPCB sub-index check."""

    pollutant: str
    value: float | None
    unit: str | None
    averaging_period_hours: float | None
    valid_hours_in_window: int | None = None
    source_kind: str = "ground_observation"


@dataclass(frozen=True)
class CpcbSubIndex:
    pollutant: str
    concentration: float
    unit: str
    sub_index: int


@dataclass(frozen=True)
class CpcbAqiResult:
    status: AqiStatus
    aqi: int | None
    category: CpcbCategory | None
    prominent_pollutant: str | None
    sub_indices: list[CpcbSubIndex]
    reason: str
    methodology_version: str = "CPCB-NAQI-2014"


def categorize_cpcb_aqi(aqi: int) -> CpcbCategory:
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Satisfactory"
    if aqi <= 200:
        return "Moderately polluted"
    if aqi <= 300:
        return "Poor"
    if aqi <= 400:
        return "Very Poor"
    return "Severe"


def _normalize_to_cpcb_unit(pollutant: str, value: float, unit: str | None) -> tuple[float, str] | None:
    clean_u = (unit or "").strip().lower().replace(" ", "")
    if not clean_u or not math.isfinite(value) or value < 0.0:
        return None
    if pollutant == "co":
        if clean_u in _MG_M3_ALIASES:
            return value, "mg/m³"
        if clean_u in _UG_M3_ALIASES:
            return value / 1000.0, "mg/m³"
        # Reject ppm/ppb without documented ambient pressure/temperature conversion.
        return None
    if clean_u in _UG_M3_ALIASES:
        return value, "μg/m³"
    if clean_u in _MG_M3_ALIASES:
        return value * 1000.0, "μg/m³"
    return None


def compute_sub_index(pollutant: str, concentration: float) -> int | None:
    """Apply exact CPCB piecewise linear interpolation without inventing unknown pollutants."""
    table = _CPCB_BREAKPOINTS.get(pollutant)
    if not table or not math.isfinite(concentration) or concentration < 0.0:
        return None

    for bp_lo, bp_hi, i_lo, i_hi in table:
        if concentration <= bp_hi:
            span_bp = bp_hi - bp_lo
            raw = ((i_hi - i_lo) / span_bp) * (concentration - bp_lo) + i_lo
            return max(0, min(500, round(raw)))

    # Extrapolation strictly capped in Severe bracket (<= 500 or above highest break proportional)
    bp_lo, bp_hi, i_lo, i_hi = table[-1]
    raw = ((i_hi - i_lo) / (bp_hi - bp_lo)) * (concentration - bp_lo) + i_lo
    return min(500, max(401, round(raw)))


def calculate_cpcb_aqi(inputs: Sequence[PollutantAggregateInput]) -> CpcbAqiResult:
    """Calculate India CPCB AQI ONLY if all official sufficiency requirements hold."""
    valid_subs: list[CpcbSubIndex] = []
    rejected_reasons: list[str] = []

    for item in inputs:
        p = item.pollutant.strip().lower()
        if p not in _CPCB_BREAKPOINTS:
            continue
        if item.source_kind != "ground_observation":
            rejected_reasons.append(f"{p}: non-observation source ({item.source_kind})")
            continue
        if item.value is None or isinstance(item.value, bool):
            continue

        req_hours = _REQUIRED_AVERAGING_HOURS[p]
        if item.averaging_period_hours is None or abs(item.averaging_period_hours - req_hours) > 0.5:
            rejected_reasons.append(f"{p}: requires {req_hours}h averaging period")
            continue

        # CPCB methodology requires minimum 16 hours data for 24h pollutants; proportional
        # completeness (>= 6h of 8h or explicitly verified >= 16h window) enforced cleanly.
        min_req_samples = _MIN_OBSERVATION_HOURS if req_hours == 24 else 6
        if item.valid_hours_in_window is None or item.valid_hours_in_window < min_req_samples:
            rejected_reasons.append(f"{p}: fewer than {min_req_samples}h valid observations")
            continue

        norm = _normalize_to_cpcb_unit(p, float(item.value), item.unit)
        if norm is None:
            rejected_reasons.append(f"{p}: incompatible or missing unit '{item.unit}'")
            continue

        conc, norm_unit = norm
        sub = compute_sub_index(p, conc)
        if sub is None:
            continue
        valid_subs.append(
            CpcbSubIndex(pollutant=p, concentration=round(conc, 3), unit=norm_unit, sub_index=sub)
        )

    has_pm = any(s.pollutant in ("pm2_5", "pm10") for s in valid_subs)
    if len(valid_subs) < _MIN_QUALIFYING_POLLUTANTS or not has_pm:
        detail = (
            "CPCB AQI requires >= 3 valid aggregated pollutants (24h, or 8h for CO/O3) with >= 16h completeness "
            "including PM2.5 or PM10."
        )
        if rejected_reasons:
            detail = f"{detail} Checks: {'; '.join(rejected_reasons[:4])}."
        return CpcbAqiResult(
            status="not_available",
            aqi=None,
            category=None,
            prominent_pollutant=None,
            sub_indices=valid_subs,
            reason=f"AQI unavailable — insufficient data. {detail}",
        )

    worst = max(valid_subs, key=lambda s: s.sub_index)
    return CpcbAqiResult(
        status="calculated_cpcb_method",
        aqi=worst.sub_index,
        category=categorize_cpcb_aqi(worst.sub_index),
        prominent_pollutant=worst.pollutant,
        sub_indices=valid_subs,
        reason=(
            f"Calculated strictly via CPCB 2014 NAQI method from {len(valid_subs)} qualifying "
            f"station rolling-window pollutants."
        ),
    )
