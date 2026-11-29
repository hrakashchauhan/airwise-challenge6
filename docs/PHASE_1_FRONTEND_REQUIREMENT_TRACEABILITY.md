# AIRWISE Phase 1 — Frontend Requirement Traceability & Coverage Analysis

**Document Status:** Phase 1 Authoritative Traceability Specification  
**Last Updated:** 2026-11-29  
**Companion Canonical Matrix:** [REQUIREMENT_TRACEABILITY_MATRIX.md](./REQUIREMENT_TRACEABILITY_MATRIX.md)  
**Governing Methodology:** [20_PROBLEM_STATEMENT_ALIGNMENT_AND_TRACEABILITY.md](../../AIRWISE_Design_Engineering_Reference_Pack/20_PROBLEM_STATEMENT_ALIGNMENT_AND_TRACEABILITY.md)  
**Boundary Constraint:** [32_PHASE_1_BACKEND_READ_ONLY_BOUNDARY.md](../../AIRWISE_Design_Engineering_Reference_Pack/32_PHASE_1_BACKEND_READ_ONLY_BOUNDARY.md)

---

## 1. Source Ingestion Record

Every requirement `REQ-001` through `REQ-028` is traced directly to the authoritative project sources inspected read-only during Phase 1 discovery:

| Source File | Exact Path | Authority Status | Primary Scope Extracted |
|---|---|---|---|
| `GOALS.md` | `/AIRWISE_CODEX_EXECUTION_PACK/GOALS.md` | Authoritative | North-star goal, 8 primary user groups, MVP outcomes, 11 explicit non-goals, 10 product principles |
| `01_PROBLEM_DEFINITION_5W2H.md` | `/AIRWISE_CODEX_EXECUTION_PACK/docs/01_PROBLEM_DEFINITION_5W2H.md` | Authoritative | Information-to-action gap, Five Whys, 5W2H resolution & cost-band guardrails, `Asia/Kolkata` timezone rule |
| `02_PERSONAS_AND_JOURNEYS.md` | `/AIRWISE_CODEX_EXECUTION_PACK/docs/02_PERSONAS_AND_JOURNEYS.md` | Authoritative | 10 composite stakeholder archetypes (Ravi through Anil), persona guardrails, 8-step cross-cutting journey |
| `05_PRODUCT_REQUIREMENTS.md` | `/AIRWISE_CODEX_EXECUTION_PACK/docs/05_PRODUCT_REQUIREMENTS.md` | Authoritative | Modules `M0`–`M9`, Non-Functional Requirements (WCAG 2.2 AA, mobile-first, degraded mode, SMTP, RLS), acceptance stories |
| `TRACEABILITY_MATRIX.md` | `/AIRWISE_CODEX_EXECUTION_PACK/docs/TRACEABILITY_MATRIX.md` | Authoritative | 21 baseline requirement-to-test expectations across data, AI, auth, RLS, history, export, deletion, backups |
| `openapi.yaml` | `/AIRWISE_APP/contracts/openapi.yaml` | Frozen Phase 1 Contract (v1.0.0) | Verified existing endpoints under `/api/v1/*` and `/api/v1/me/*`, strict enums, nullable fields |
| `32_PHASE_1_BACKEND_READ_ONLY_BOUNDARY.md` | `/AIRWISE_Design_Engineering_Reference_Pack/32_PHASE_1_BACKEND_READ_ONLY_BOUNDARY.md` | Authoritative Phase 1 Guardrail | Read-only backend boundary, zero invented endpoints, `DEP-*` tracking rules |

---

## 2. Requirement ID Index (`REQ-001` – `REQ-028`) & Disposition Summary

| Disposition | Count | Requirement IDs |
|---|---|---|
| `IMPLEMENTED_IN_PHASE_1` | 21 | `REQ-001`, `REQ-002`, `REQ-003`, `REQ-004`, `REQ-005`, `REQ-006`, `REQ-008`, `REQ-009`, `REQ-010`, `REQ-012`, `REQ-014`, `REQ-015`, `REQ-016`, `REQ-017`, `REQ-018`, `REQ-019`, `REQ-020`, `REQ-024`, `REQ-025`, `REQ-026`, `REQ-028` |
| `EXISTING_AND_PRESERVED` | 2 | `REQ-022` (Source Health), `REQ-027` (Backend Security, RLS, Redaction, Backup Runbook) |
| `BLOCKED_BY_EXISTING_BACKEND_CAPABILITY` | 5 | `REQ-007` (`DEP-04`), `REQ-011` (`DEP-01`), `REQ-013` (`DEP-02`/`DEP-03`), `REQ-021` (`DEP-06` full deletion; JSON export implemented), `REQ-023` (`DEP-05`) |
| `DEFERRED_TO_LATER_PHASE` | 0 (in `REQ-001`–`REQ-028`; non-goals tracked in §3.7) | Institutional/future modules from `02_PERSONAS_AND_JOURNEYS.md` (#9 Alex, #10 Anil) and `GOALS.md` non-goals are recorded as explicit Phase 2+ boundaries in §3.7 |

*Exact counts across the 28 rows in [REQUIREMENT_TRACEABILITY_MATRIX.md](./REQUIREMENT_TRACEABILITY_MATRIX.md):*
- `IMPLEMENTED_IN_PHASE_1`: **21** (`REQ-001`–`REQ-006`, `REQ-008`–`REQ-010`, `REQ-012`, `REQ-014`–`REQ-020`, `REQ-024`–`REQ-026`, `REQ-028`)
- `EXISTING_AND_PRESERVED`: **2** (`REQ-022`, `REQ-027`)
- `BLOCKED_BY_EXISTING_BACKEND_CAPABILITY`: **5** (`REQ-007`, `REQ-011`, `REQ-013`, `REQ-021`, `REQ-023`)
*(Note: `REQ-003` Google OAuth UI/callback is implemented in Phase 1 frontend and remains operationally gated by `EXT-02` Supabase/Google OAuth dashboard setup; `REQ-002` public email verification is gated by `EXT-03` custom SMTP.)*

---

## 3. Mandatory 7 Coverage & Gap Views (`20_PROBLEM_STATEMENT_ALIGNMENT` Section 6)

### 3.1 View 1: Source -> Requirements Coverage

| Source Document / Section | Mapped Requirement IDs | Coverage Notes |
|---|---|---|
| `05_PRODUCT_REQUIREMENTS.md` — Scope (English/Hindi-ready) | `REQ-028` | `en`/`hi` profile locale & plain-language architecture |
| `05_PRODUCT_REQUIREMENTS.md` — `M0` Account, identity, profile & history | `REQ-001`, `REQ-002`, `REQ-003`, `REQ-004`, `REQ-005`, `REQ-007`, `REQ-020`, `REQ-021`, `REQ-027` | Covers guest access, Auth, Google OAuth, RLS profile, P0 minimization, saved areas, history, export/delete |
| `05_PRODUCT_REQUIREMENTS.md` — `M1` Onboarding & location | `REQ-001`, `REQ-004`, `REQ-005`, `REQ-006`, `REQ-007` | Manual selector, consented geolocation, persona/budget/accessibility onboarding |
| `05_PRODUCT_REQUIREMENTS.md` — `M2` Air-quality overview | `REQ-008`, `REQ-009`, `REQ-010`, `REQ-011`, `REQ-013` | `record_type` separation, provenance/freshness, missing/stale states, CPCB AQI (`DEP-01`), station map/history (`DEP-02`/`DEP-03`) |
| `05_PRODUCT_REQUIREMENTS.md` — `M3` Forecast & weather context | `REQ-008`, `REQ-009`, `REQ-012` | Open-Meteo CAMS forecast labelling, time step/grid resolution, IMD weather gap noted |
| `05_PRODUCT_REQUIREMENTS.md` — `M4` Personalized daily plan | `REQ-014`, `REQ-015` | Deterministic 2–5 cited actions, safe generic fallback |
| `05_PRODUCT_REQUIREMENTS.md` — `M5` Indoor air checklist | `REQ-016` | Combustion/smoke/ventilation checklist, anti-myth guardrails |
| `05_PRODUCT_REQUIREMENTS.md` — `M6` Worker & rural guidance | `REQ-017`, `REQ-028` | No blanket "stay indoors", livelihood-respecting low-bandwidth guidance |
| `05_PRODUCT_REQUIREMENTS.md` — `M7` Assistant chat | `REQ-018` | Grounded explanation, `evidence_ids` validation, non-blocking `503`/disabled fallback |
| `05_PRODUCT_REQUIREMENTS.md` — `M8` Feedback & learning | `REQ-019` | Action status (`completed`, `not_feasible`, etc.), weekly/monthly behavioural reports |
| `05_PRODUCT_REQUIREMENTS.md` — `M9` Admin / source health | `REQ-022` | Sanitized `/api/v1/source-status` exposure without secrets |
| `05_PRODUCT_REQUIREMENTS.md` — Non-Functional Requirements | `REQ-024`, `REQ-025`, `REQ-026`, `REQ-027`, `REQ-028` | Mobile-first clarity, WCAG 2.2 AA, caching/degraded mode, log redaction/SMTP/backups |
| `02_PERSONAS_AND_JOURNEYS.md` — Ananya alerts & persona journeys | `REQ-023` (plus `REQ-001`–`REQ-021`) | Concise alert preferences/delivery (`DEP-05`) |
| `TRACEABILITY_MATRIX.md` — All 21 baseline rows | `REQ-001`–`REQ-004`, `REQ-006`, `REQ-008`–`REQ-010`, `REQ-014`, `REQ-016`–`REQ-021`, `REQ-025`, `REQ-027` | 100% of baseline rows mapped to atomic `REQ-*` IDs |

### 3.2 View 2: Requirements -> Personas & Stakeholder Archetypes

| Persona / Archetype | Directly Served Requirement IDs |
|---|---|
| General Resident (`resident`) | `REQ-001`–`REQ-015`, `REQ-018`–`REQ-028` |
| **Ravi, 46** (Small farmer) & **Imran, 34** (Roadside vendor) (`outdoor_worker`) | `REQ-001`, `REQ-006`, `REQ-008`–`REQ-010`, `REQ-014`, `REQ-015`, `REQ-017`, `REQ-019`, `REQ-024`–`REQ-028` |
| **Sunita, 38** (Rural homemaker) (`household_cook`) | `REQ-001`, `REQ-006`, `REQ-014`, `REQ-015`, `REQ-016`, `REQ-019`, `REQ-024`–`REQ-028` |
| **Ananya, 36** (Working parent) (`caregiver`) | `REQ-001`–`REQ-007`, `REQ-012`, `REQ-014`, `REQ-016`, `REQ-018`–`REQ-021`, `REQ-023`–`REQ-026` |
| **Arjun, 21** (Student commuter) (`student_commuter`) | `REQ-001`, `REQ-006`, `REQ-007`, `REQ-008`–`REQ-013`, `REQ-014`, `REQ-024`–`REQ-026` |
| **Shanti, 72** (Older adult) (`older_adult`) | `REQ-001`, `REQ-002`, `REQ-006`, `REQ-008`, `REQ-014`, `REQ-015`, `REQ-024`, `REQ-025`, `REQ-028` |
| **Dr Kavya** (Atmospheric scientist reviewer) | `REQ-008`, `REQ-009`, `REQ-010`, `REQ-011`, `REQ-012`, `REQ-013`, `REQ-022` |
| **Dr Raghav** (Public-health researcher reviewer) | `REQ-005`, `REQ-014`, `REQ-015`, `REQ-016`, `REQ-017`, `REQ-018`, `REQ-019`, `REQ-020` |

### 3.3 View 3: Personas -> Journeys & Screens

- Detailed 9-stage mappings (`J1`–`J8`) live in [PHASE_1_PERSONA_AND_JOURNEY_MAP.md](./PHASE_1_PERSONA_AND_JOURNEY_MAP.md) and [PRODUCT_PERSONAS_AND_FLOWS.md](./PRODUCT_PERSONAS_AND_FLOWS.md).
- Every active consumer persona (`resident`, `student_commuter`, `outdoor_worker`, `caregiver`, `household_cook`, `older_adult`) has a complete guest-accessible and authenticated completion path across `/`, `/explore`, `/plan`, `/indoor`, `/trends`, `/history`, `/saved`, `/settings`, and `/auth/*` without hitting dead-end controls.

### 3.4 View 4: Phase 1 Screens -> Controls & API Dependencies

| Route | Key UI Controls | Consumed Existing Endpoints (`openapi.yaml`) | Phase 2 Backend Blockers |
|---|---|---|---|
| `/` | City picker, GPS consent button, Data Type badge (`Forecast`/`Demo`), Pollutant summary cards, Top 2–5 Plan cards, Evidence Explainer Drawer, Save Air Check button | `GET /api/v1/air/summary`, `GET /api/v1/air/forecast`, `POST /api/v1/plan`, `POST /api/v1/assistant/message`, `POST /api/v1/me/air-checks` | `DEP-01` (CPCB AQI & live station observations), `EXT-04` (live OpenAI assistant key) |
| `/explore` | City search/presets, India Airshed Map/Table switcher, Manual WGS84 lookup, Source Health summary | `GET /api/v1/air/summary`, `GET /api/v1/source-status` | `DEP-02` (`/api/v1/air/stations` + map tiles) |
| `/map` | Selected area summary card, CAMS ~45 km coverage note, Phase 2 station map boundary notice | `GET /api/v1/air/summary`, `GET /api/v1/source-status` | `DEP-02` (`/api/v1/air/stations` + map tiles) |
| `/plan` | Persona/Budget/Routine/Goals selectors, Generate Plan button, Action cards (`evidence_ids`, `cost_band`), Action Status buttons, Save Plan Snapshot | `POST /api/v1/plan`, `POST /api/v1/me/plans`, `POST /api/v1/me/actions`, `PATCH /api/v1/me/actions/{id}` | None (fully supported by Phase 1 backend) |
| `/indoor` | Cooking/combustion, visible smoke, ventilation toggles -> Generate Indoor Guidance | `POST /api/v1/plan`, `POST /api/v1/me/actions` | None (fully supported by Phase 1 backend) |
| `/trends` | 24–72h Forecast selector, Saved-history Pollutant Trends & Coverage diagnostics, Upstream station history notice | `GET /api/v1/air/forecast`, `GET /api/v1/me/reports/trends`, `GET /api/v1/me/reports/coverage` | `DEP-03` (`/api/v1/air/history` upstream station archive) |
| `/history` | Tabs (`Air Checks`, `Saved Plans`, `Actions`, `Weekly/Monthly Report`), Local-to-cloud import, Delete item / Clear all, JSON Export | `GET/DELETE /api/v1/me/air-checks*`, `/air-checks/import`, `/plans*`, `/actions`, `/reports/{summary, weekly, monthly}` | None (requires `EXT-01` migration applied on target Supabase) |
| `/saved` | Add/remove/select Saved Places (device-local), Cloud-sync Phase 2 notice | None (LocalStorage only in Phase 1) | `DEP-04` (`saved_locations` + `/api/v1/me/saved-locations`) |
| `/alerts` | Phase 2 automated alerts notice + guidance on checking forecast windows | None | `DEP-05` (`/api/v1/me/alerts` + alert scheduler) |
| `/settings` | Profile editor, Preferences editor, `history_enabled` consent toggle, AI quota meter, JSON export, Sign out, Account Deletion boundary notice, Source Health | `GET/POST/PATCH /api/v1/me/profile`, `GET/PUT /api/v1/me/preferences`, `GET /api/v1/me/ai-usage`, `GET /api/v1/source-status` | `DEP-06` (`DELETE /api/v1/me` full `auth.users` deletion) |
| `/auth/*` | Login, Signup, Forgot Password, Reset Password, OAuth/Verification Callback | Supabase Auth SDK (`/auth/v1/*`) | `EXT-02` (Google OAuth), `EXT-03` (Custom SMTP) |

### 3.5 View 5: API & Domain Capabilities -> Data Sources & Database Tables

| Domain Capability | Backend Route / Service | Live Data Source / DB Table (`20261129000001_identity_history_schema.sql`) | Current Limitation |
|---|---|---|---|
| Environmental Summary & Forecast | `AirService` (`/api/v1/air/summary`, `/forecast`) | `open_meteo_cams` (~45 km, 3-hourly CAMS Global) + `demo_fixture` fallback | `cpcb_ogd`, `openaq_v3`, `imd_weather` disabled (`disabled_sources.py`) |
| Source Health | `/api/v1/source-status` | In-memory `AdapterHealth` + disabled provider metadata | No admin UI mutation endpoints in Phase 1 |
| Deterministic Daily Plan | `recommendation_engine.py` (`/api/v1/plan`) | Curated rule set + `evidence_ids` | Evaluates passed pollutants/context; no live CPCB AQI input yet |
| Grounded Assistant | `assistant_service.py` (`/api/v1/assistant/message`) | Curated evidence passages + optional OpenAI Responses API | Disabled unless `OPENAI_CHAT_ENABLED=true` & key set (`EXT-04`) |
| Profile & Preferences | `/api/v1/me/profile`, `/preferences` | `public.profiles`, `public.user_preferences` (RLS `auth.uid()`) | Requires `EXT-01` migration applied in Supabase |
| Saved Snapshots & Actions | `/api/v1/me/air-checks*`, `/plans*`, `/actions*` | `public.air_check_history`, `public.plan_history`, `public.action_history` (RLS) | `saved_locations` omitted by migration design (`DEP-04`) |
| Behavioural & Trend Reports | `/api/v1/me/reports/*` | Aggregated from user's `air_check_history`, `plan_history`, `action_history` | Only reflects user-saved checks, not continuous station archives (`DEP-03`) |
| Daily AI Quota | `/api/v1/me/ai-usage` | `public.ai_usage_daily` + `consume_ai_daily_quota` RPC | Server-enforced; read-only to user |

### 3.6 View 6: Requirements -> Acceptance Criteria & Test IDs

Every single requirement `REQ-001` through `REQ-028` maps to explicit acceptance criteria and one or more test IDs across `AUTH-01..08`, `LOC-01..02`, `DATA-01..05`, `PLAN-01..02`, `SAVE-01..02`, `ALERT-01`, `PERF-01`, `A11Y-01..03`, and `VIS-01..02`. See [REQUIREMENT_TRACEABILITY_MATRIX.md](./REQUIREMENT_TRACEABILITY_MATRIX.md).

### 3.7 View 7: Mandatory Gap & Conflict Audit Report

1. **Unmapped source requirements:** **None.** Every module `M0`–`M9`, all NFRs, and all 21 rows of `TRACEABILITY_MATRIX.md` are mapped to `REQ-001`–`REQ-028`.
2. **Features without an originating requirement:** **None.** Every Phase 1 route (`/`, `/explore`, `/map`, `/plan`, `/indoor`, `/trends`, `/history`, `/saved`, `/alerts`, `/settings`, `/auth/*`) traces directly to `M0`–`M9`, `02_PERSONAS_AND_JOURNEYS.md`, or `05_PRODUCT_REQUIREMENTS.md`.
3. **Requirements without a proposed implementation:** **None.** Requirements blocked by missing backend APIs (`REQ-007`, `REQ-011`, `REQ-013`, `REQ-021` deletion, `REQ-023`) have explicit Phase 1 truthful UI states/workarounds AND tracked `DEP-01`–`DEP-06` entries in [PHASE_2_BACKEND_DEPENDENCIES.md](./PHASE_2_BACKEND_DEPENDENCIES.md).
4. **Requirements without tests:** **None.** All 28 requirements bind to defined `AUTH-*`, `LOC-*`, `DATA-*`, `PLAN-*`, `SAVE-*`, `ALERT-*`, `PERF-*`, `A11Y-*`, or `VIS-*` test IDs.
5. **Features whose API/data dependency is unavailable in Phase 1:**
   - Official CPCB National AQI & station observations (`REQ-011` -> `DEP-01`)
   - Spatial monitoring station pins & map tiles (`REQ-013` -> `DEP-02`)
   - Upstream historical station series (`REQ-013` -> `DEP-03`)
   - Cross-device cloud Saved Places (`REQ-007` -> `DEP-04`)
   - Server-side threshold & routine alerts (`REQ-023` -> `DEP-05`)
   - Self-serve full `auth.users` account deletion (`REQ-021` -> `DEP-06`)
   - External ops configs: `EXT-01` (migration sync), `EXT-02` (Google OAuth), `EXT-03` (custom SMTP), `EXT-04` (OpenAI key).
6. **User journeys with no accessible completion path:** **None.** Guest and authenticated journeys complete core decision loops; blocked cloud features degrade gracefully with honest UI boundaries.
7. **Explicitly Deferred Institutional/Future Scope (`DEFERRED_TO_LATER_PHASE` / Non-Goals):**
   - Archetype #9 (**Alex**, Climate systems engineer scenario simulator) and Archetype #10 (**Anil**, Municipal ward/enforcement dashboard) remain out of Phase 1 per `GOALS.md` explicit non-goals.
   - Phone/SMS OTP login, household multi-member/child sub-profiles, and verified regional agri-subsidy directories (`M6` full module) remain deferred beyond Phase 1.
