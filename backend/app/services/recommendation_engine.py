"""Deterministic, evidence-grounded recommendation engine (no LLM)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from app.data.evidence import validate_evidence_ids
from app.schemas.api import (
    ActionPriority,
    BudgetPreference,
    ForecastResponse,
    PlanAction,
    PlanRecordType,
    PlanRequest,
    PlanResponse,
    PollutantValue,
)

RULE_VERSION = "airwise-rules-1.1.0"

ConcentrationTier = Literal["unknown", "lower", "elevated", "high", "very_high"]
_ALLOWED_UG_M3_UNITS = frozenset({"μg/m³", "ug/m3", "µg/m³", "ug/m^3", "mcg/m3"})


def _is_ug_m3(unit: str | None) -> bool:
    if not unit:
        return True  # Omitted unit treated as canonical ug/m3 only when value came from schema
    return unit.strip().lower().replace(" ", "") in _ALLOWED_UG_M3_UNITS


def _extract_pollutant_map(pollutants: list[PollutantValue]) -> tuple[dict[str, float], list[str]]:
    values: dict[str, float] = {}
    unit_notes: list[str] = []
    for item in pollutants:
        if item.value is None:
            continue
        if not _is_ug_m3(item.unit):
            unit_notes.append(
                f"{item.pollutant.upper()} unit '{item.unit}' is incompatible with μg/m³ thresholds and was omitted from tier classification."
            )
            continue
        values[item.pollutant] = item.value
    return values, unit_notes


def classify_concentration_tier(pollutants: list[PollutantValue]) -> tuple[ConcentrationTier, str]:
    """Classify planning bands without calculating or implying Indian CPCB AQI."""
    pmap, unit_notes = _extract_pollutant_map(pollutants)
    tiered_pollutants = {name: value for name, value in pmap.items() if name in {"pm2_5", "pm10", "no2", "o3", "so2"}}
    if not tiered_pollutants:
        if unit_notes:
            return "unknown", unit_notes[0]
        if "co" in pmap:
            return "unknown", "CO concentration is present but is not assigned an AIRWISE planning band."
        return "unknown", "No numeric pollutant readings were provided."

    # These are conservative exposure-planning bands, not official AQI levels.
    # Evaluate every supported pollutant independently so one lower particulate
    # value cannot mask a higher NO2, O3, or SO2 planning band.
    tier_rank = 0
    for pollutant, value in tiered_pollutants.items():
        if pollutant == "pm2_5":
            rank = 4 if value >= 90 else 3 if value >= 60 else 2 if value >= 30 else 1
        elif pollutant == "pm10":
            rank = 4 if value >= 250 else 3 if value >= 100 else 2 if value >= 50 else 1
        elif pollutant == "no2":
            rank = 2 if value >= 80 else 1
        elif pollutant == "o3":
            rank = 2 if value >= 100 else 1
        else:  # so2
            rank = 2 if value >= 80 else 1
        tier_rank = max(tier_rank, rank)

    labels = {"pm2_5": "PM2.5", "pm10": "PM10", "no2": "NO2", "o3": "O3", "so2": "SO2"}
    basis_parts = [f"{labels[name]}={value:.1f} ug/m3" for name, value in tiered_pollutants.items()]
    if "co" in pmap:
        basis_parts.append(f"CO={pmap['co']:.1f} ug/m3 (not tiered)")

    rank_to_tier: dict[int, ConcentrationTier] = {
        0: "unknown",
        1: "lower",
        2: "elevated",
        3: "high",
        4: "very_high",
    }
    return rank_to_tier[tier_rank], ", ".join(basis_parts) if basis_parts else "available pollutant concentrations"


@dataclass(frozen=True)
class ForecastAssessment:
    peak_time: datetime
    tier: ConcentrationTier
    basis: str
    pollutants: list[PollutantValue]
    quality_status: str
    source_ref: str

    @property
    def peak_time_ist(self) -> str:
        india_time = self.peak_time.astimezone(timezone(timedelta(hours=5, minutes=30)))
        return india_time.strftime("%H:%M IST")


_TIER_RANK: dict[ConcentrationTier, int] = {
    "unknown": 0,
    "lower": 1,
    "elevated": 2,
    "high": 3,
    "very_high": 4,
}


def _assess_model_forecast(
    forecast: ForecastResponse | None,
) -> tuple[ForecastAssessment | None, str | None]:
    if forecast is None:
        return None, None
    if (
        forecast.record_type != "forecast"
        or forecast.source.provider != "open_meteo_cams"
        or forecast.source.data_kind != "model_forecast"
    ):
        return None, "A non-live, non-CAMS, or non-forecast response was excluded from precaution triggers."
    if forecast.quality_status not in ("valid", "partial"):
        return None, f"The CAMS forecast quality is {forecast.quality_status}; it was not used to trigger precautions."

    now = datetime.now(timezone.utc)
    horizon_end = now + timedelta(hours=24)
    points = [
        point for point in forecast.points
        if now - timedelta(hours=1) <= point.valid_time <= horizon_end
    ]
    if not points:
        return None, "CAMS returned no current or upcoming intervals for the 24-hour planning window."

    assessments: list[tuple[int, datetime, ConcentrationTier, str, list[PollutantValue]]] = []
    for point in points:
        tier, basis = classify_concentration_tier(point.pollutants)
        if tier != "unknown":
            assessments.append((_TIER_RANK[tier], point.valid_time, tier, basis, point.pollutants))
    if not assessments:
        return None, "The CAMS forecast had no supported numeric pollutant values for the AIRWISE planning bands."

    # In a tie, use the earliest interval at the highest band so the plan warns
    # before the first forecasted higher-exposure window.
    rank, peak_time, tier, basis, pollutants = max(assessments, key=lambda item: (item[0], -item[1].timestamp()))
    grid = f" (~{forecast.source.grid_resolution_km:g} km grid)" if forecast.source.grid_resolution_km else ""
    source_ref = f"{forecast.source.source_name} 24-hour model forecast{grid}"
    return ForecastAssessment(
        peak_time=peak_time,
        tier=tier,
        basis=basis,
        pollutants=pollutants,
        quality_status=forecast.quality_status,
        source_ref=source_ref,
    ), None


def _budget_allows(action_cost: BudgetPreference, user_budget: BudgetPreference) -> bool:
    order = {"no_cost": 0, "low_cost": 1, "flexible": 2}
    return order[action_cost] <= order[user_budget]


def _source_ref(req: PlanRequest, record_type: PlanRecordType) -> str:
    if record_type == "demo":
        return "DEMO — NOT LIVE DATA (fictional sample fixture)"
    if req.source_name:
        quality = f" ({req.quality_status})" if req.quality_status else ""
        return f"{req.source_name}{quality}"
    if record_type == "forecast":
        quality = f" ({req.quality_status})" if req.quality_status else ""
        return f"Modelled forecast{quality}"
    if record_type == "observation":
        return "Source-reported station observation"
    if record_type == "model_estimate":
        return "Modelled air estimate"
    return "General precautionary guidance (no verified local readings)"


def _priority_for_ambient(tier: ConcentrationTier, record_type: PlanRecordType, quality_status: str | None) -> ActionPriority:
    if record_type in ("demo", "unknown") or quality_status in ("stale", "partial", "suspect", "unavailable", "demo"):
        return "low" if tier in ("unknown", "lower") else "medium"
    if tier in ("high", "very_high"):
        return "high"
    if tier == "elevated":
        return "medium"
    return "low"


def _apply_time_hint(default_timing: str, req: PlanRequest) -> str:
    if req.time_of_day == "morning":
        return f"{default_timing} (noted: morning rush/inversion hours often trap street emissions)"
    if req.time_of_day == "evening":
        return f"{default_timing} (noted: evening traffic and calm winds can slow dispersion)"
    if req.time_of_day == "night":
        return f"{default_timing} (noted: overnight cooling can trap local smoke)"
    if req.time_of_day == "midday":
        return f"{default_timing} (noted: midday mixing is often higher, though local dust/ozone may vary)"
    return default_timing


def _indoor_action(
    req: PlanRequest,
    tier: ConcentrationTier,
    source_ref: str,
    *,
    particulate_tier: ConcentrationTier,
) -> PlanAction:
    indoor = req.indoor_context
    has_combustion = bool(indoor and indoor.cooking_or_combustion_present)
    has_smoke = bool(indoor and indoor.visible_smoke)
    vent_limited = bool(indoor and indoor.ventilation_limited)
    goals = set(req.goals)

    if has_combustion or has_smoke:
        if vent_limited:
            return PlanAction(
                id="ACT_INDOOR_SOURCE_CONTROL_LIMITED_VENT",
                title="Reduce indoor smoke at the source and use targeted short ventilation bursts",
                why=(
                    "Active cooking or visible indoor combustion smoke can raise indoor particles above outdoor levels, "
                    "while limited ventilation slows clearing. Never blindly keep all openings sealed during active smoke."
                ),
                timing="During cooking or any indoor combustion",
                effort="low",
                cost_band="no_cost",
                evidence_ids=validate_evidence_ids(["E011", "E010", "E003"]),
                limitations=[
                    "Indoor concentration is not directly measured without a calibrated indoor monitor.",
                    "Structural kitchen fuel or housing constraints may limit exhaust options.",
                ],
                relevant_pollutant_or_condition="Indoor combustion PM2.5 / visible smoke + limited ventilation",
                priority="high",
                data_source_ref=source_ref,
            )
        return PlanAction(
            id="ACT_INDOOR_VENT_COOKING_SMOKE",
            title="Vent cooking and combustion smoke outdoors while keeping lids on pots",
            why=(
                "Indoor cooking, biomass, incense, or coil smoke concentrates fine particles indoors. "
                "Even when outdoor air is elevated, brief targeted exhaust or cross-ventilation away from busy roads helps clear indoor smoke."
            ),
            timing="While cooking and for 15–20 minutes afterward",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E011", "E010", "E003"]),
            limitations=[
                "Conditional advice: close street-facing windows again once visible indoor smoke clears if outdoor pollution remains high.",
                "Indoor air levels are unknown without an indoor sensor.",
            ],
            relevant_pollutant_or_condition="Indoor cooking / combustion particles (PM2.5, CO)",
            priority="high",
            data_source_ref=source_ref,
        )

    if "reduce_dust" in goals:
        return PlanAction(
            id="ACT_INDOOR_DAMP_CLEANING_DUST_CONTROL",
            title="Use damp mopping/wiping instead of dry sweeping and time window airing to quieter traffic",
            why=(
                "Dry sweeping resuspends settled PM10 and coarse household dust back into breathing height; "
                "damp cleaning cuts indoor dust without hardware cost."
            ),
            timing=_apply_time_hint("Daily cleaning and midday lower-traffic airing", req),
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E010", "E011", "E003"]),
            limitations=[
                "Indoor particle levels are not measured without a sensor.",
                "Pause window airing if nearby construction or waste burning starts.",
            ],
            relevant_pollutant_or_condition="Indoor resuspended dust (PM10 / PM2.5)",
            priority="medium" if tier in ("elevated", "high", "very_high") else "low",
            data_source_ref=source_ref,
        )

    if particulate_tier in ("high", "very_high") and req.air_record_type != "demo" and req.quality_status not in ("stale", "partial", "suspect"):
        return PlanAction(
            id="ACT_INDOOR_CONDITIONAL_BUFFER",
            title="Close exterior windows during peak outdoor haze/traffic, but avoid indoor combustion",
            why=(
                "With higher ambient particle levels, reducing outdoor infiltration during peak traffic or morning/evening inversion hours "
                "can help only if indoor sources (incense, frying without exhaust, smoking) are kept off."
            ),
            timing=_apply_time_hint("Peak traffic and evening stillness hours; briefly air out during lower-haze midday windows", req),
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010", "E011"]),
            limitations=[
                "Do not keep rooms sealed if indoor smoke, cooking fumes, or heat stress build up.",
                "Indoor concentrations depend on room leakage and are unmeasured without a monitor.",
            ],
            relevant_pollutant_or_condition="High ambient PM2.5 / PM10 infiltration vs. indoor source buildup",
            priority="high",
            data_source_ref=source_ref,
        )

    return PlanAction(
        id="ACT_INDOOR_BALANCED_VENTILATION",
        title="Use cross-ventilation during lower-traffic hours and keep indoor combustion minimal",
        why=(
            "Measured or modelled outdoor levels are not confirmed in the highest band, or current data is stale/incomplete; "
            "conditional natural ventilation during quieter traffic windows helps prevent stale indoor air buildup."
        ),
        timing=_apply_time_hint("Midday or lower-traffic periods; pause if nearby burning or road dust appears", req),
        effort="low",
        cost_band="no_cost",
        evidence_ids=validate_evidence_ids(["E011", "E003"]),
        limitations=[
            "Local street smoke, construction dust, or neighbour burning may not appear in coarse area data.",
            "Indoor air is not directly measured.",
        ],
        relevant_pollutant_or_condition="Conditional indoor-outdoor air exchange",
        priority="low" if tier in ("unknown", "lower") else "medium",
        data_source_ref=source_ref,
    )


def _persona_action(
    req: PlanRequest,
    tier: ConcentrationTier,
    basis: str,
    record_type: PlanRecordType,
    source_ref: str,
) -> PlanAction:
    persona = req.persona
    routine = set(req.routine)
    goals = set(req.goals)
    ambient_priority = _priority_for_ambient(tier, record_type, req.quality_status)

    if persona == "outdoor_worker" or "outdoor_work" in routine:
        return PlanAction(
            id="ACT_OUTDOOR_WORKER_PACING",
            title="Shift heavy physical exertion to lower-haze periods and take shaded breaks away from idling exhaust",
            why=(
                f"Based on {basis}, outdoor work limits your ability to stay indoors. "
                "Stepping back from roadside idling vehicles during rest breaks and pacing heavy tasks lowers peak exposure without halting livelihood."
            ),
            timing=_apply_time_hint("Rest breaks and highest-traffic/dust work intervals", req),
            effort="medium",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "Workplace schedules may restrict break timing; structural employer dust/emission controls are primary.",
                "Does not quantify personal inhaled dose or guarantee safety.",
            ],
            relevant_pollutant_or_condition=f"Outdoor occupational exposure ({basis})",
            priority=ambient_priority,
            data_source_ref=source_ref,
        )

    if ("exercise" in routine or "outdoor_fitness" in goals) and tier in ("elevated", "high", "very_high"):
        return PlanAction(
            id="ACT_OUTDOOR_EXERCISE_MODIFICATION",
            title="Swap vigorous outdoor exercise for lower-intensity indoor or midday movement during elevated haze",
            why=(
                f"Higher breathing rates during vigorous exercise increase air intake when ambient levels are elevated ({basis}). "
                "Shifting intensity or moving to an unsmoky indoor space reduces peak particulate intake."
            ),
            timing=_apply_time_hint("During elevated concentration forecast or roadside rush hours", req),
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "Indoor workout spaces should remain smoke-free and comfortably ventilated.",
                "Does not quantify personal inhaled dose or guarantee safety.",
            ],
            relevant_pollutant_or_condition=f"Exertion-related ambient intake ({basis})",
            priority=ambient_priority,
            data_source_ref=source_ref,
        )

    if persona == "student_commuter" or "commute" in routine or "school" in routine or "safe_commute" in goals:
        return PlanAction(
            id="ACT_COMMUTE_TIMING_AND_BUFFER",
            title="Avoid waiting directly beside idling traffic and shift non-essential outdoor travel off peak hours",
            why=(
                f"Concentrations near busy junctions exceed coarse grid averages ({basis}). "
                "Standing a few metres back from tailpipes and using enclosed or less-congested transit times reduces kerbside spikes."
            ),
            timing=_apply_time_hint("Morning and evening commute or school travel windows", req),
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E004"]),
            limitations=[
                "Coarse data cannot rank which specific street route is cleanest.",
            ],
            relevant_pollutant_or_condition=f"Traffic corridor PM2.5 / NO2 ({basis})",
            priority=ambient_priority,
            data_source_ref=source_ref,
        )

    if persona == "caregiver" or "caregiving" in routine or "protect_children" in goals:
        return PlanAction(
            id="ACT_CAREGIVER_OUTDOOR_PLAY_SHIFT",
            title="Move vigorous outdoor play or errands to midday when dispersion is often better, watching local haze",
            why=(
                f"Given current context ({basis}), shifting active outdoor time away from early-morning/late-evening stagnation "
                "is a low-burden precaution for children and dependents."
            ),
            timing=_apply_time_hint("Midday window instead of rush-hour or dusk", req),
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "General precautionary scheduling only; consult a clinician for any respiratory symptoms.",
            ],
            relevant_pollutant_or_condition=f"Child / dependent outdoor timing ({basis})",
            priority=ambient_priority,
            data_source_ref=source_ref,
        )

    if persona == "older_adult":
        return PlanAction(
            id="ACT_OLDER_ADULT_GENTLE_ROUTINE",
            title="Choose gentler indoor or shaded midday movement when ambient particulate levels are elevated",
            why=(
                f"Current data ({basis}) suggests moderating strenuous outdoor walks during peak traffic or haze while keeping daily mobility comfortable."
            ),
            timing=_apply_time_hint("Replace early-morning roadside walks during hazy mornings", req),
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "Not medical advice; follow your doctor's existing care plan and seek prompt care for symptoms.",
            ],
            relevant_pollutant_or_condition=f"Ambient particulate caution for older adults ({basis})",
            priority=ambient_priority,
            data_source_ref=source_ref,
        )

    if persona == "household_cook" or "cooking" in routine or "cleaner_cooking" in goals:
        return PlanAction(
            id="ACT_HOUSEHOLD_COOK_CLEANER_PRACTICE",
            title="Prioritise dry fuel, lid-covered simmering, and clean-burning options where accessible",
            why=(
                "Covering vessels reduces cooking time and smoke output, while avoiding damp fuel or waste burning cuts concentrated kitchen smoke."
            ),
            timing="Every meal preparation cycle",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E011", "E010"]),
            limitations=[
                "Fuel cost and access constraints affect clean-cooking options; structural subsidy programmes matter.",
            ],
            relevant_pollutant_or_condition="Household cooking smoke (PM2.5, CO)",
            priority="high" if (req.indoor_context and req.indoor_context.visible_smoke) else "medium",
            data_source_ref=source_ref,
        )

    return PlanAction(
        id="ACT_RESIDENT_ROUTINE_TIMING",
        title="Schedule outdoor errands for midday hours and keep damp-dusting instead of dry sweeping",
        why=(
            f"Using damp wiping prevents resuspended household dust, and midday errands often coincide with better atmospheric mixing ({basis})."
        ),
        timing=_apply_time_hint("Midday errands and daily home cleaning", req),
        effort="low",
        cost_band="no_cost",
        evidence_ids=validate_evidence_ids(["E003", "E010"]),
        limitations=[
            "Coarse area context cannot reflect sudden local dust or waste-burning plumes.",
        ],
        relevant_pollutant_or_condition=f"Daily household & outdoor errand exposure ({basis})",
        priority=ambient_priority,
        data_source_ref=source_ref,
    )


def _optional_mitigation_action(
    req: PlanRequest,
    tier: ConcentrationTier,
    record_type: PlanRecordType,
    source_ref: str,
) -> PlanAction:
    # Paid gear requires complete, fresh, non-demo data plus a budget allowance.
    data_justifies_gear = record_type not in ("demo", "unknown") and req.quality_status in (None, "valid")
    particulate_pollutants = [
        pollutant for pollutant in req.pollutants if pollutant.pollutant in ("pm2_5", "pm10")
    ]
    particulate_tier, _ = classify_concentration_tier(particulate_pollutants)

    if data_justifies_gear and _budget_allows("flexible", req.budget_preference) and particulate_tier in ("high", "very_high"):
        return PlanAction(
            id="ACT_PORTABLE_HEPA_BEDROOM",
            title="Use an appropriately sized HEPA air cleaner in a closed-window sleeping room if budget allows",
            why=(
                "In a room with doors/windows closed and no indoor combustion, a HEPA purifier can lower indoor fine particles; "
                "prioritise source control before any hardware purchase."
            ),
            timing="Overnight or main indoor rest hours",
            effort="medium",
            cost_band="flexible",
            evidence_ids=validate_evidence_ids(["E003", "E011"]),
            limitations=[
                "Requires ongoing electricity and replacement filters; effectiveness drops if windows stay wide open.",
                "Does not remove gaseous pollutants unless fitted with sufficient activated carbon.",
            ],
            relevant_pollutant_or_condition="Indoor fine particles (PM2.5) during high outdoor haze",
            priority="medium",
            data_source_ref=source_ref,
        )

    if data_justifies_gear and _budget_allows("low_cost", req.budget_preference) and particulate_tier in ("elevated", "high", "very_high"):
        return PlanAction(
            id="ACT_FIT_RESPIRATOR_HIGH_EXPOSURE",
            title="Consider a well-fitting N95/FFP2-style respirator during unavoidable smoky or dusty outdoor periods",
            why=(
                "For unavoidable outdoor commutes or dusty work during elevated PM2.5/PM10 intervals, a snug, well-fitted particulate respirator "
                "reduces particulate inhalation better than loose cloth coverings."
            ),
            timing="Unavoidable outdoor travel or smoky intervals",
            effort="medium",
            cost_band="low_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "Does not filter gases (NO2, O3, CO) and leaks reduce effectiveness if poorly fitted or uncomfortable.",
                "Never guarantees complete protection; discontinue if breathing feels strained.",
            ],
            relevant_pollutant_or_condition="Unavoidable outdoor PM2.5 / PM10 exposure",
            priority="medium",
            data_source_ref=source_ref,
        )

    return PlanAction(
        id="ACT_ZERO_COST_DATA_AND_SOURCE_CHECK",
        title="Check forecast trend windows before leaving and avoid local waste or leaf burning",
        why=(
            "Watching upcoming 3-hourly changes helps pick quieter outdoor windows at zero cost, "
            "while avoiding local burning prevents immediate neighbourhood smoke spikes."
        ),
        timing="Once in the morning and before evening travel",
        effort="low",
        cost_band="no_cost",
        evidence_ids=validate_evidence_ids(["E004", "E007", "E003"]),
        limitations=[
            "Model forecasts show regional trends (~45 km grid), not block-by-block pollution.",
        ],
        relevant_pollutant_or_condition="Forecast timing & neighbourhood combustion prevention",
        priority="low",
        data_source_ref=source_ref,
    )


def _forecast_window_action(
    assessment: ForecastAssessment,
    *,
    source_ref: str,
) -> PlanAction | None:
    if assessment.tier not in ("elevated", "high", "very_high"):
        return None

    priority: ActionPriority = "high" if assessment.quality_status == "valid" and assessment.tier in ("high", "very_high") else "medium"
    return PlanAction(
        id="ACT_FORECAST_ACTIVITY_WINDOW",
        title=f"Plan demanding outdoor activity around the forecasted {assessment.tier.replace('_', ' ')} window",
        why=(
            f"The backend's next-24-hour CAMS forecast reaches its highest AIRWISE planning band around "
            f"{assessment.peak_time_ist}: {assessment.basis}. This is a regional model trend, not an official AQI or a street-level reading."
        ),
        timing=(
            f"When practical, move vigorous outdoor activity away from around {assessment.peak_time_ist}; "
            "check the nearest current station reading and local public-health alerts before time-sensitive travel."
        ),
        effort="low",
        cost_band="no_cost",
        evidence_ids=validate_evidence_ids(["E003", "E004", "E010"]),
        limitations=[
            "CAMS Global is a coarse regional grid and may miss roadside, neighbourhood, or indoor changes.",
            "This is general exposure-planning guidance, not a medical assessment or a guarantee that any time is risk-free.",
        ],
        relevant_pollutant_or_condition=f"Forecast ambient concentrations ({assessment.basis})",
        priority=priority,
        data_source_ref=source_ref,
    )


def build_daily_plan(
    req: PlanRequest,
    *,
    forecast: ForecastResponse | None = None,
    forecast_unavailable_reason: str | None = None,
) -> PlanResponse:
    """Generate feasible actions from the strongest valid current or backend forecast signal."""
    record_type: PlanRecordType = req.air_record_type or ("unknown" if not req.pollutants else "model_estimate")
    quality_status = req.quality_status
    tier, basis = classify_concentration_tier(req.pollutants)
    source_ref = _source_ref(req, record_type)
    current_tier = tier
    forecast_assessment, forecast_rejection = _assess_model_forecast(forecast)
    forecast_used = bool(
        forecast_assessment
        and record_type != "demo"
        and _TIER_RANK[forecast_assessment.tier] >= _TIER_RANK[tier]
    )

    if forecast_used and forecast_assessment is not None:
        record_type = "forecast"
        quality_status = forecast_assessment.quality_status
        basis = f"next-24-hour CAMS peak around {forecast_assessment.peak_time_ist}: {forecast_assessment.basis}"
        source_ref = forecast_assessment.source_ref
        if req.source_name and req.source_name not in source_ref and req.air_record_type == "observation":
            source_ref = f"{source_ref} + current {req.source_name} observation"
        tier = forecast_assessment.tier
    elif forecast_assessment is not None and req.source_name:
        source_ref = f"{source_ref}; CAMS forecast checked"

    selected_pollutants = (
        forecast_assessment.pollutants
        if forecast_used and forecast_assessment is not None
        else req.pollutants
    )
    rule_req = req.model_copy(
        update={
            "air_record_type": record_type,
            "quality_status": quality_status,
            "pollutants": selected_pollutants,
        }
    )
    particulate_tier, _ = classify_concentration_tier(
        [pollutant for pollutant in selected_pollutants if pollutant.pollutant in ("pm2_5", "pm10")]
    )
    raw_candidates = [
        _indoor_action(rule_req, tier, source_ref, particulate_tier=particulate_tier),
        _persona_action(rule_req, tier, basis, record_type, source_ref),
    ]
    if forecast_used and forecast_assessment is not None:
        forecast_action = _forecast_window_action(forecast_assessment, source_ref=source_ref)
        if forecast_action is not None:
            raw_candidates.append(forecast_action)
    raw_candidates.append(_optional_mitigation_action(rule_req, tier, record_type, source_ref))

    # Deduplicate action IDs (e.g., if goals/routines overlapped) and enforce strict budget invariant
    seen_ids: set[str] = set()
    filtered: list[PlanAction] = []
    for act in raw_candidates:
        if act.id in seen_ids:
            continue
        if _budget_allows(act.cost_band, req.budget_preference):
            seen_ids.add(act.id)
            filtered.append(act)

    if len(filtered) < 2:
        fallback = PlanAction(
            id="ACT_FALLBACK_LOCAL_AWARENESS",
            title="Watch visible local haze/smoke and keep water and shade handy outdoors",
            why="When area air data is missing or strict no-cost limits apply, noticing immediate roadside smoke and pacing activity remains practical.",
            timing="Throughout the day",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003"]),
            limitations=["Visual haze is an imperfect proxy for invisible gases and fine particles."],
            relevant_pollutant_or_condition="Local visual smoke/dust awareness",
            priority="low",
            data_source_ref=source_ref,
        )
        if fallback.id not in seen_ids:
            filtered.append(fallback)

    limitations: list[str] = []
    if record_type == "demo":
        limitations.append("DEMO — NOT LIVE DATA: This plan was generated using fictional demo air records.")
    elif quality_status == "stale":
        limitations.append(
            "STALE FORECAST WARNING: This plan uses cached forecast data that may not reflect current outdoor conditions."
        )
    elif record_type in ("forecast", "model_estimate"):
        limitations.append(
            "Modelled forecast/estimate basis (~45 km grid): not a street-level measurement or official Indian CPCB AQI."
        )

    if req.latitude is not None:
        if forecast_used and forecast_assessment is not None:
            if forecast_assessment.quality_status == "partial":
                limitations.append("CAMS pollutant coverage is partial; available values are used and missing values are never treated as zero.")
            limitations.append("Forecast timing is regional guidance; check nearer-term station data and local alerts before changing essential plans.")
        elif forecast_assessment is not None and current_tier != "unknown":
            if quality_status == "valid":
                limitations.append("The current verified reading is at least as elevated as the forecast peak; the plan prioritizes the current reading.")
            else:
                limitations.append("The current summary has at least as elevated a planning band as the forecast peak; verify it with a fresh station reading before time-sensitive decisions.")
        else:
            limitations.append(
                forecast_unavailable_reason
                or forecast_rejection
                or "A verified fresh CAMS forecast was unavailable; this plan uses current data only."
            )

    _, unit_notes = _extract_pollutant_map(selected_pollutants)
    limitations.extend(unit_notes)
    if record_type == "unknown" or tier == "unknown":
        limitations.append(
            "Current pollutant readings were incomplete or unavailable; guidance reflects general precautionary principles."
        )

    if "pm2_5" not in {p.pollutant for p in selected_pollutants if p.value is not None} and selected_pollutants:
        limitations.append("PM2.5 reading was unavailable; fine-particle severity may be under-represented.")
    if any(p.pollutant == "co" and p.value is not None for p in selected_pollutants):
        limitations.append(
            "Ambient CO model values do not measure indoor carbon monoxide and are not used to set an AIRWISE planning band."
        )

    limitations.extend(
        [
            "Decision-support only: not medical diagnosis, treatment, medication advice, or a personal inhaled-dose estimate.",
            "Individual precautions do not solve structural air pollution; clean-air policy and source reduction remain essential (WHO).",
        ]
    )

    canonical_seed = json.dumps(
        {
            "rule_version": RULE_VERSION,
            "persona": req.persona,
            "budget": req.budget_preference,
            "routine": sorted(set(req.routine)),
            "goals": sorted(set(req.goals)),
            "time_of_day": req.time_of_day,
            "record_type": record_type,
            "quality_status": quality_status,
            "tier": tier,
            "basis": basis,
            "forecast_peak_at": forecast_assessment.peak_time.isoformat() if forecast_used and forecast_assessment else None,
            "action_ids": [a.id for a in filtered],
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(canonical_seed.encode("utf-8")).hexdigest()[:12]

    return PlanResponse(
        plan_id=f"plan-{digest}",
        rule_version=RULE_VERSION,
        record_type=record_type,
        actions=filtered,
        limitations=limitations,
    )
