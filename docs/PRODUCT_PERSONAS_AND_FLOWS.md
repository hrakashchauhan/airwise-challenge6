# AIRWISE Product Personas & Flows — Executive Index

**Document Status:** Phase 1 Companion Index  
**Full Specification:** [PHASE_1_PERSONA_AND_JOURNEY_MAP.md](./PHASE_1_PERSONA_AND_JOURNEY_MAP.md)  
**Source Authority:** [02_PERSONAS_AND_JOURNEYS.md](../../AIRWISE_CODEX_EXECUTION_PACK/docs/02_PERSONAS_AND_JOURNEYS.md), [05_PRODUCT_REQUIREMENTS.md](../../AIRWISE_CODEX_EXECUTION_PACK/docs/05_PRODUCT_REQUIREMENTS.md), [openapi.yaml](../contracts/openapi.yaml)

---

## 1. Purpose & Relationship to Detailed Map

This document provides the concise executive reference for **who AIRWISE serves**, **how the 10 stakeholder archetypes map to the 6 API persona enums**, and **how every Phase 1 route participates in end-to-end user flows**. For full 9-stage step-by-step journey breakdowns (`Trigger -> Entry point -> Context acquisition -> Main decision -> Evidence inspection -> Action -> Confirmation -> Recovery path -> Return condition`), consult [PHASE_1_PERSONA_AND_JOURNEY_MAP.md](./PHASE_1_PERSONA_AND_JOURNEY_MAP.md).

> **Research Integrity Reminder:** The 10 named stakeholder archetypes (**Ravi, Sunita, Imran, Ananya, Arjun, Shanti, Dr Kavya, Dr Raghav, Alex, Anil**) are **fictional composite design archetypes**, not real interview evidence or institutionally endorsed cohorts.

---

## 2. Quick Mapping: 10 Stakeholder Archetypes -> 6 Consumer Persona Contexts -> Primary Routes

| Archetype | Role Type | `PlanRequest.persona` Enum | Primary Phase 1 Routes | Phase 1 Status |
|---|---|---|---|---|
| **Ravi, 46** (Small farmer near Patna) | Consumer (Rural / Outdoor) | `outdoor_worker` | `/`, `/plan`, `/trends`, `/explore` | Core plan supported; verified agri scheme directory deferred (`M6`) |
| **Sunita, 38** (Rural homemaker) | Consumer (Household Cook) | `household_cook` | `/indoor`, `/plan`, `/`, `/settings` | Core checklist & low/no-cost rules supported (`M5`) |
| **Imran, 34** (Roadside vendor) | Consumer (Outdoor Worker) | `outdoor_worker` | `/`, `/plan`, `/explore`, `/history` | Shift-feasible guidance & feedback logging supported (`M4`, `M6`, `M8`) |
| **Ananya, 36** (Working parent) | Consumer (Caregiver) | `caregiver` | `/`, `/plan`, `/history`, `/alerts`, `/explore` | Plans & history supported; automated alerts blocked (`DEP-05`) |
| **Arjun, 21** (Student commuter) | Consumer (Student Commuter) | `student_commuter` | `/`, `/explore`, `/trends`, `/map`, `/saved` | Forecast timing supported; live station map blocked (`DEP-02`), cloud saved places blocked (`DEP-04`) |
| **Shanti, 72** (Older adult) | Consumer (Older Adult) | `older_adult` | `/`, `/plan`, `/settings`, `/auth/*` | WCAG 2.2 AA large-type plain language + `en`/`hi` locale |
| **Dr Kavya** (Atmospheric scientist) | Verification / Reviewer | N/A (Audit mode) | `/explore`, `/map`, `/trends`, `/settings` | Provenance, `data_kind`, `quality_status`, and Source Health exposed |
| **Dr Raghav** (Public-health researcher) | Verification / Reviewer | N/A (Audit mode) | `/plan`, `/history`, `/explore`, `/settings` | `evidence_ids`, `rule_version`, and behavioural-only reporting enforced |
| **Alex** (Climate systems engineer) | Future Institutional | N/A | None in Phase 1 | Explicitly deferred (`GOALS.md` non-goal: city emissions simulator) |
| **Anil** (Municipal policymaker) | Future Institutional | N/A | None in Phase 1 | Explicitly deferred (`GOALS.md` non-goal: enforcement/ward dashboard) |
| *(Baseline)* General Indian Resident | Consumer (Default) | `resident` | `/`, `/explore`, `/plan`, `/saved`, `/history` | Default Phase 1 experience (Guest or Authenticated) |

---

## 3. Core Flow Architecture Across Phase 1 Routes

```text
Entry & Identity:
  Guest Immediate Access ──▶ / (Today Overview)
  Registered Access      ──▶ /auth/login | /auth/signup | /auth/forgot-password ──▶ /auth/callback ──▶ /

Environmental Context & Evidence:
  / (Coarse City + Top Summary + 2–5 Actions)
    ├── /explore  (Manual City Search, Provenance, Source Health, Grounded AI Assistant)
    ├── /map      (Spatial Coverage & Explicit Station-Map Boundary Notice [DEP-02])
    └── /trends   (24–72h Forecast Curves + Authenticated Saved-History Trends [DEP-03])

Decision & Action Loops:
  /plan    (Persona + Budget + Routine + Goals ──▶ Deterministic Actions + Status Feedback)
  /indoor  (Household Combustion & Ventilation Checklist ──▶ Conditional Indoor/Outdoor Actions)

Continuity, Preferences & Honest Boundaries:
  /history  (Saved Air Checks, Immutable Saved Plans, Action Feedback, Weekly/Monthly Reports)
  /saved    (Device-Local Saved Places in Phase 1; Cloud Sync Boundary Notice [DEP-04])
  /alerts   (Truthful Phase 1 Unavailable Notice for Automated Threshold Alerts [DEP-05])
  /settings (Profile, Preferences, Consent, JSON Export, Account Deletion Notice [DEP-06], Source Health)
```

---

## 4. Non-Negotiable Experience Guardrails Across All Flows

1. **Guest Mode First:** Core overview, manual city selection, forecast, deterministic daily plan, and indoor checklist must work without account creation or browser GPS.
2. **Truthful Provenance:** Every flow separates `observation`, `forecast` (Open-Meteo CAMS ~45 km), `model_estimate`, and `demo` (`DEMO — NOT LIVE DATA`).
3. **No Medical or Dose Claims:** Never diagnose, treat, score individual disease risk, or claim inhaled dose from city AQI.
4. **No Fake Persistence or Stubbed Controls:** Saved Places cloud sync (`/saved`), automated Alerts (`/alerts`), live station map (`/map`), upstream station history (`/trends`), and full `auth.users` deletion (`/settings`) must visibly declare Phase 1 backend boundaries rather than faking success.
