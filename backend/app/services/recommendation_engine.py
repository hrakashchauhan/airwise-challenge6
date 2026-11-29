"""Deterministic, evidence-grounded recommendation engine (no LLM)."""
from __future__ import annotations

import hashlib
import json
from typing import Literal

from app.data.evidence import validate_evidence_ids
from app.schemas.api import (
    BudgetPreference,
    PlanAction,
    PlanRecordType,
    PlanRequest,
    PlanResponse,
    PollutantValue,
)

RULE_VERSION = "airwise-rules-1.0.0"

ConcentrationTier = Literal["unknown", "lower", "elevated", "high", "very_high"]


def _extract_pollutant_map(pollutants: list[PollutantValue]) -> dict[str, float]:
    values: dict[str, float] = {}
    for item in pollutants:
        if item.value is not None:
            values[item.pollutant] = item.value
    return values


def classify_concentration_tier(pollutants: list[PollutantValue]) -> tuple[ConcentrationTier, str]:
    """Classify ambient concentration band internally without computing Indian CPCB AQI."""
    pmap = _extract_pollutant_map(pollutants)
    pm25 = pmap.get("pm2_5")
    pm10 = pmap.get("pm10")
    no2 = pmap.get("no2")
    o3 = pmap.get("o3")

    if pm25 is None and pm10 is None and no2 is None and o3 is None:
        return "unknown", "No numeric pollutant readings were provided."

    # Heuristic exposure-planning concentration tiers (ug/m3) — explicitly NOT CPCB AQI.
    tier_rank = 0
    basis_parts: list[str] = []

    if pm25 is not None:
        basis_parts.append(f"PM2.5={pm25:.1f} ug/m3")
        if pm25 >= 90:
            tier_rank = max(tier_rank, 4)
        elif pm25 >= 60:
            tier_rank = max(tier_rank, 3)
        elif pm25 >= 30:
            tier_rank = max(tier_rank, 2)
        else:
            tier_rank = max(tier_rank, 1)

    if pm10 is not None:
        basis_parts.append(f"PM10={pm10:.1f} ug/m3")
        if pm10 >= 250:
            tier_rank = max(tier_rank, 4)
        elif pm10 >= 100:
            tier_rank = max(tier_rank, 3)
        elif pm10 >= 50:
            tier_rank = max(tier_rank, 2)
        else:
            tier_rank = max(tier_rank, 1)

    if no2 is not None and tier_rank < 2 and no2 >= 80:
        basis_parts.append(f"NO2={no2:.1f} ug/m3")
        tier_rank = max(tier_rank, 2)

    if o3 is not None and tier_rank < 2 and o3 >= 100:
        basis_parts.append(f"O3={o3:.1f} ug/m3")
        tier_rank = max(tier_rank, 2)

    rank_to_tier: dict[int, ConcentrationTier] = {
        0: "unknown",
        1: "lower",
        2: "elevated",
        3: "high",
        4: "very_high",
    }
    return rank_to_tier[tier_rank], ", ".join(basis_parts) if basis_parts else "available pollutant concentrations"


def _budget_allows(action_cost: BudgetPreference, user_budget: BudgetPreference) -> bool:
    order = {"no_cost": 0, "low_cost": 1, "flexible": 2}
    return order[action_cost] <= order[user_budget]


def _indoor_action(req: PlanRequest, tier: ConcentrationTier) -> PlanAction:
    indoor = req.indoor_context
    has_combustion = bool(indoor and indoor.cooking_or_combustion_present)
    has_smoke = bool(indoor and indoor.visible_smoke)
    vent_limited = bool(indoor and indoor.ventilation_limited)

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
        )

    if tier in ("high", "very_high"):
        return PlanAction(
            id="ACT_INDOOR_CONDITIONAL_BUFFER",
            title="Close exterior windows during peak outdoor haze/traffic, but avoid indoor combustion",
            why=(
                "With higher ambient particle levels, reducing outdoor infiltration during peak traffic or morning/evening inversion hours "
                "can help only if indoor sources (incense, frying without exhaust, smoking) are kept off."
            ),
            timing="Peak traffic and evening stillness hours; briefly air out during lower-haze midday windows",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010", "E011"]),
            limitations=[
                "Do not keep rooms sealed if indoor smoke, cooking fumes, or heat stress build up.",
                "Indoor concentrations depend on room leakage and are unmeasured without a monitor.",
            ],
        )

    return PlanAction(
        id="ACT_INDOOR_BALANCED_VENTILATION",
        title="Use cross-ventilation during lower-traffic hours and keep indoor combustion minimal",
        why=(
            "Measured or modelled outdoor levels are not in the highest band, or current data is incomplete; "
            "balanced natural ventilation during quieter traffic windows helps prevent stale indoor air buildup."
        ),
        timing="Midday or lower-traffic periods; pause if nearby burning or road dust appears",
        effort="low",
        cost_band="no_cost",
        evidence_ids=validate_evidence_ids(["E011", "E003"]),
        limitations=[
            "Local street smoke, construction dust, or neighbour burning may not appear in coarse area data.",
        ],
    )


def _persona_action(req: PlanRequest, tier: ConcentrationTier, basis: str) -> PlanAction:
    persona = req.persona
    routine = set(req.routine)

    if persona == "outdoor_worker" or "outdoor_work" in routine:
        return PlanAction(
            id="ACT_OUTDOOR_WORKER_PACING",
            title="Shift heavy physical exertion to lower-haze periods and take shaded breaks away from idling exhaust",
            why=(
                f"Based on {basis}, outdoor work limits your ability to stay indoors. "
                "Stepping back from roadside idling vehicles during rest breaks and pacing heavy tasks lowers peak exposure without halting livelihood."
            ),
            timing="Rest breaks and highest-traffic/dust work intervals",
            effort="medium",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "Workplace schedules may restrict break timing; structural employer dust/emission controls are primary.",
                "Does not quantify personal inhaled dose or guarantee safety.",
            ],
        )

    if persona == "student_commuter" or "commute" in routine or "school" in routine:
        return PlanAction(
            id="ACT_COMMUTE_TIMING_AND_BUFFER",
            title="Avoid waiting directly beside idling traffic and shift non-essential outdoor travel off peak hours",
            why=(
                f"Concentrations near busy junctions exceed coarse grid averages ({basis}). "
                "Standing a few metres back from tailpipes and using enclosed or less-congested transit times reduces kerbside spikes."
            ),
            timing="Morning and evening commute or school travel windows",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E004"]),
            limitations=[
                "Coarse data cannot rank which specific street route is cleanest.",
            ],
        )

    if persona == "caregiver":
        return PlanAction(
            id="ACT_CAREGIVER_OUTDOOR_PLAY_SHIFT",
            title="Move vigorous outdoor play or errands to midday when dispersion is often better, watching local haze",
            why=(
                f"Given current context ({basis}), shifting active outdoor time away from early-morning/late-evening stagnation "
                "is a low-burden precaution for children and dependents."
            ),
            timing="Midday window instead of rush-hour or dusk",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "General precautionary scheduling only; consult a clinician for any respiratory symptoms.",
            ],
        )

    if persona == "older_adult":
        return PlanAction(
            id="ACT_OLDER_ADULT_GENTLE_ROUTINE",
            title="Choose gentler indoor or shaded midday movement when ambient particulate levels are elevated",
            why=(
                f"Current data ({basis}) suggests moderating strenuous outdoor walks during peak traffic or haze while keeping daily mobility comfortable."
            ),
            timing="Replace early-morning roadside walks during hazy mornings",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "Not medical advice; follow your doctor's existing care plan and seek prompt care for symptoms.",
            ],
        )

    if persona == "household_cook" or "cooking" in routine:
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
        )

    # Default resident / home / exercise persona
    if "exercise" in routine and tier in ("high", "very_high"):
        return PlanAction(
            id="ACT_RESIDENT_EXERCISE_MODIFICATION",
            title="Swap vigorous outdoor exercise for lower-intensity indoor movement during high-particulate intervals",
            why=f"Higher breathing rates during vigorous exercise increase air intake when ambient levels are elevated ({basis}).",
            timing="During high-concentration forecast or hazy hours",
            effort="low",
            cost_band="no_cost",
            evidence_ids=validate_evidence_ids(["E003", "E010"]),
            limitations=[
                "Indoor workout spaces should remain smoke-free and comfortably ventilated.",
            ],
        )

    return PlanAction(
        id="ACT_RESIDENT_ROUTINE_TIMING",
        title="Schedule outdoor errands for midday hours and keep damp-dusting instead of dry sweeping",
        why=(
            f"Using damp wiping prevents resuspended household dust, and midday errands often coincide with better atmospheric mixing ({basis})."
        ),
        timing="Midday errands and daily home cleaning",
        effort="low",
        cost_band="no_cost",
        evidence_ids=validate_evidence_ids(["E003", "E010"]),
        limitations=[
            "Coarse area context cannot reflect sudden local dust or waste-burning plumes.",
        ],
    )


def _optional_mitigation_action(req: PlanRequest, tier: ConcentrationTier) -> PlanAction:
    # Offer affordable physical protection or indoor filtration ONLY within budget_preference.
    if _budget_allows("low_cost", req.budget_preference) and tier in ("elevated", "high", "very_high"):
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
                "Never guarantee complete protection; discontinue if breathing feels strained.",
            ],
        )

    if _budget_allows("flexible", req.budget_preference) and tier in ("high", "very_high"):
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
            ],
        )

    # Strict no_cost fallback (also valid for all budgets)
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
    )


def build_daily_plan(req: PlanRequest) -> PlanResponse:
    """Deterministically generate 3 feasible daily actions with provenance and limitations."""
    record_type: PlanRecordType = req.air_record_type or ("unknown" if not req.pollutants else "model_estimate")
    tier, basis = classify_concentration_tier(req.pollutants)

    candidates = [
        _indoor_action(req, tier),
        _persona_action(req, tier, basis),
        _optional_mitigation_action(req, tier),
    ]

    # Enforce strict budget filter as an invariant
    filtered = [act for act in candidates if _budget_allows(act.cost_band, req.budget_preference)]
    if len(filtered) < 2:
        filtered.append(
            PlanAction(
                id="ACT_FALLBACK_LOCAL_AWARENESS",
                title="Watch visible local haze/smoke and keep water and shade handy outdoors",
                why="When area air data is missing or strict no-cost limits apply, noticing immediate roadside smoke and pacing activity remains practical.",
                timing="Throughout the day",
                effort="low",
                cost_band="no_cost",
                evidence_ids=validate_evidence_ids(["E003"]),
                limitations=["Visual haze is an imperfect proxy for invisible gases and fine particles."],
            )
        )

    limitations: list[str] = []
    if record_type == "demo":
        limitations.append("DEMO — NOT LIVE DATA: This plan was generated using fictional demo air records.")
    elif record_type in ("forecast", "model_estimate"):
        limitations.append(
            "Modelled forecast/estimate basis (~45 km grid): not a street-level measurement or official Indian CPCB AQI."
        )
    elif record_type == "unknown" or tier == "unknown":
        limitations.append(
            "Current pollutant readings were incomplete or unavailable; guidance reflects general precautionary principles."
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
            "routine": sorted(req.routine),
            "record_type": record_type,
            "tier": tier,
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
