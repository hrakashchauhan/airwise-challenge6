# AIRWISE Phase 1 — Persona & End-to-End Journey Map

**Document Status:** Phase 1 Authoritative Product Specification  
**Last Updated:** 2026-11-29  
**Primary Sources:**
- [GOALS.md](../../AIRWISE_CODEX_EXECUTION_PACK/GOALS.md)
- [01_PROBLEM_DEFINITION_5W2H.md](../../AIRWISE_CODEX_EXECUTION_PACK/docs/01_PROBLEM_DEFINITION_5W2H.md)
- [02_PERSONAS_AND_JOURNEYS.md](../../AIRWISE_CODEX_EXECUTION_PACK/docs/02_PERSONAS_AND_JOURNEYS.md)
- [05_PRODUCT_REQUIREMENTS.md](../../AIRWISE_CODEX_EXECUTION_PACK/docs/05_PRODUCT_REQUIREMENTS.md)
- [openapi.yaml](../contracts/openapi.yaml)

---

## 1. Research Integrity & Archetype Governance

> **Research Integrity Notice (`02_PERSONAS_AND_JOURNEYS.md`):**  
> All ten stakeholder names and demographic descriptions below (**Ravi, Sunita, Imran, Ananya, Arjun, Shanti, Dr Kavya, Dr Raghav, Alex, Anil**) are **fictional composite design archetypes** created to structure product decisions. They are **not** real interview subjects, empirical survey cohorts, or outputs endorsed by IIT Bombay, MIT, ICMR, or any named institution. Every assumption attached to these archetypes remains subject to field validation under `03_RESEARCH_PROTOCOL.md`.

In addition, per `05_PRODUCT_REQUIREMENTS.md` (User roles), the six primary consumer patterns are **contextual modes**, not separate account types. In the frozen OpenAPI v1.0.0 contract (`contracts/openapi.yaml`, `PlanRequest.persona`), they are represented by six deterministic persona enums:

1. `resident`
2. `student_commuter`
3. `outdoor_worker`
4. `caregiver`
5. `household_cook`
6. `older_adult`

---

## 2. The 10 Original Stakeholder Archetypes & Phase 1 Role Mapping

| # | Stakeholder Archetype (Composite) | Environment & Real-World Constraints | Core Job-to-be-Done | Product & Trust Guardrails | Mapped Consumer Persona Enum / Phase 1 Scope |
|---|---|---|---|---|---|
| 1 | **Ravi, 46** — Small farmer near Patna | Outdoor agricultural work, seasonal regional episodes, fuel/machinery constraints, patchy rural connectivity | Plan outdoor field work and discover viable residue-management support without threatening household income | Never blame farmer/field for regional episodes; separate regional forecast from local observation; show official agri support only when verified; never advise abandoning essential work | `outdoor_worker` (Phase 1 basic context-aware actions; rural agri support links deferred/flagged under `M6`) |
| 2 | **Sunita, 38** — Rural homemaker | Indoor kitchen smoke, solid/mixed cooking fuel, household duties, strict affordability limits | Reduce indoor smoke exposure without unrealistic renovation or purifier purchase advice | Never assume LPG/electric cooking or renovation budget; evaluate indoor sources before recommending "close windows"; verify scheme eligibility via official source | `household_cook` (Phase 1 `/indoor` checklist + `no_cost`/`low_cost` daily plan rules) |
| 3 | **Imran, 34** — Roadside vendor | 9–11 hour outdoor roadside shift; cannot leave income-generating location | Find feasible break timings, micro-shift adjustments, and worksite source reduction without losing livelihood | Never default to "stay indoors"; respect livelihood constraint; surface feasible break/mask/worksite guidance when backed by evidence | `outdoor_worker` (Phase 1 `/plan` + `/explore` shift-aware deterministic guidance) |
| 4 | **Ananya, 36** — Working parent | School drop-offs, caregiving duties, full-time job, child exposure concerns | Quickly decide school commute, outdoor play, and home ventilation routines | General non-clinical guidance only (never medical diagnosis or asthma treatment plan); all health fields omitted/optional in P0 | `caregiver` (Phase 1 `/plan`, `/indoor`, `/alerts` preview state) |
| 5 | **Arjun, 21** — Student commuter | Tight cost/time trade-offs across walking, cycling, bus, and metro | Balance travel time, cost, personal exposure, and transport emissions | Show exposure vs. mode tradeoffs only when route-specific data exist; explicitly state when street/route readings are unavailable (no "cleanest route" fabrication) | `student_commuter` (Phase 1 `/`, `/explore`, `/plan`, `/map` limitation state) |
| 6 | **Shanti, 72** — Older adult | Limited digital literacy, needs large readable text, plain language, and accessibility | Understand daily safety steps at a glance without decoding dense charts | Large typography, WCAG 2.2 AA contrast, clear data timestamps, plain-language summary, optional Hindi (`hi`) locale; never promise an activity is "safe" | `older_adult` (Phase 1 `/`, `/plan`, `/settings` accessibility & locale controls) |
| 7 | **Dr Kavya** — Atmospheric scientist archetype | Evaluates station representativeness, spatial interpolation risk, QC flags, and model bias | Audit whether AIRWISE faithfully represents environmental data and uncertainty | Expose `provider`, `source_name`, `data_kind`, `model_name`, `grid_resolution_km`, `time_step_hours`, `valid_time`, `retrieved_at`, `quality_status`, `averaging_period`, and `limitations` | Reviewer / Verification Persona (`/explore`, `/map`, `/trends`, `/settings` Source Health) |
| 8 | **Dr Raghav** — Public-health researcher archetype | Audits clinical-claim boundaries, equity, behavioural validity, and evidence provenance | Verify advice is safe, non-diagnostic, feasible, and grounded in reviewed citations | Versioned `rule_version` + `evidence_ids`; separate behavioural completion (`action_history`) from unmeasured exposure/clinical claims | Reviewer / Verification Persona (`/plan`, `/history`, `/explore` Evidence Inspector) |
| 9 | **Alex** — Climate systems engineer archetype | Analyzes energy, transport, heat, emissions, and meteorology interactions | Avoid single-cause oversimplification and prepare for scenario modelling | Keep climate/emissions modelling strictly out of MVP consumer claims; do not present modelled estimates as observed impact | Future Scope (`DEFERRED_TO_LATER_PHASE` — scenario simulator explicitly excluded by `GOALS.md`) |
| 10 | **Anil** — Municipal policymaker archetype | Navigates fragmented departments, ward complaints, and accountability gaps | Connect citizen/public evidence to verified local source inventory and workflows | Treat citizen observations as unverified reports, not source-apportionment proof; display agency workflows only when verified | Future Scope (`DEFERRED_TO_LATER_PHASE` — civic enforcement/dashboard excluded by `GOALS.md`) |

---

## 3. The 6 Consumer App Persona Contexts (`PlanRequest.persona`)

| Enum Value | Primary Composite Archetypes Served | Default Priority Signals in Phase 1 UI | Honesty & Feasibility Guardrails |
|---|---|---|---|
| `resident` | General urban/peri-urban resident (baseline) | Ambient summary, 24–72h forecast trend, home ventilation timing, local saved area | Clearly distinguishes CAMS ~45 km forecast from missing ground station observations |
| `student_commuter` | **Arjun, 21** | Morning/evening commute windows, forecast trend curves, low/no-cost transit timing | Explicitly notes absence of street-level or route-specific pollution sensors |
| `outdoor_worker` | **Imran, 34** & **Ravi, 46** | Feasible break timing, shift planning, low-cost dust/exposure reduction, hydration/rest cues | Prohibits "stay indoors all day" advice; prioritizes livelihood-compatible actions |
| `caregiver` | **Ananya, 36** | School-hour outlook, indoor/outdoor play timing, household source checks, alert rules preview | Zero medical diagnosis or child disease-risk scoring; general guidance only |
| `household_cook` | **Sunita, 38** | Indoor combustion/ventilation checklist (`/indoor`), smoke-escape timing vs. ambient air | Never assumes LPG/electric kitchen or purifier budget; evaluates indoor vs. outdoor tradeoff |
| `older_adult` | **Shanti, 72** | Calm, high-contrast summary card, plain-language walk timing, large readable cards | Never claims any air level is "completely safe"; highlights data age and fallback |

---

## 4. Phase 1 Route Inventory & Functional Responsibilities

| Route | Primary Role in Phase 1 Architecture | Auth Requirement | Primary Backend Contract / Local Fallback |
|---|---|---|---|
| `/` | **Today Overview (Home)** — Primary decision screen showing coarse location, honest data badge (`Forecast` / `Model Estimate` / `Demo`), pollutant cards, 2–5 deterministic priority actions, and freshness/limitations | Guest + Authenticated | `GET /api/v1/air/summary`, `GET /api/v1/air/forecast`, `POST /api/v1/plan` |
| `/explore` | **City / Area Search & Provenance Explorer** — Manual city presets + coordinate lookup, 24–72h forecast chart, full provider metadata (`Open-Meteo CAMS`, disabled `cpcb_ogd`/`openaq_v3`/`imd_weather`), and optional grounded AI Assistant | Guest + Authenticated | `GET /api/v1/air/summary`, `GET /api/v1/air/forecast`, `GET /api/v1/source-status`, `POST /api/v1/assistant/message` |
| `/map` | **Spatial Coverage & Station Map** — Displays chosen area context, CAMS ~45 km grid explanation, and truthful `BLOCKED_BY_EXISTING_BACKEND_CAPABILITY` state for live station pins (`DEP-02`) | Guest + Authenticated | `GET /api/v1/air/summary`, `GET /api/v1/source-status` (No `/api/v1/air/stations` in Phase 1) |
| `/plan` | **Personalized Daily Plan** — Persona (`resident`, `student_commuter`, `outdoor_worker`, `caregiver`, `household_cook`, `older_adult`), budget (`no_cost`, `low_cost`, `flexible`), routine & goal selectors -> 2–5 cited actions + action status recording + Save Plan snapshot | Guest (local) / Auth (cloud save + actions) | `POST /api/v1/plan`, `POST /api/v1/me/plans`, `POST /api/v1/me/actions`, `PATCH /api/v1/me/actions/{id}` |
| `/indoor` | **Indoor Air & Cooking Checklist** — Household questionnaire (cooking fuel/combustion, visible smoke, kitchen separation, ventilation limits) feeding `indoor_context` into deterministic plan rules with anti-myth guardrails | Guest + Authenticated | `POST /api/v1/plan` (with `indoor_context`), `POST /api/v1/me/actions` |
| `/trends` | **Forecast & Saved History Trends** — Forward 24–72h modelled forecast curves (guest/auth) + saved-history pollutant trend & coverage diagnostics (`/api/v1/me/reports/trends`, `/coverage`) + explicit Phase 2 note for upstream historical station archive (`DEP-03`) | Guest (forecast) / Auth (saved-history trends) | `GET /api/v1/air/forecast`, `GET /api/v1/me/reports/trends`, `GET /api/v1/me/reports/coverage` |
| `/history` | **Saved Snapshots & Behavioural Reports** — Lists saved Air Checks, immutable Saved Plans, Action Completion log (`completed`, `not_feasible`, etc.), Weekly/Monthly summaries, local-to-cloud import, single/bulk clear, and JSON export | Authenticated (Guest sees local-device checks + sign-in prompt) | `GET/POST/DELETE /api/v1/me/air-checks`, `/air-checks/import`, `/plans`, `/actions`, `/reports/{summary, weekly, monthly}` |
| `/saved` | **Saved Places** — Manages user's pinned Indian cities/areas in device-local storage in Phase 1 with quick-switch to `/` & `/explore`, while surfacing an explicit cloud-sync unavailable/Phase 2 notice (`DEP-04`) | Guest + Authenticated (local-only in Phase 1) | LocalStorage persistence (`DEP-04` `/api/v1/me/saved-locations` missing in Phase 1) |
| `/alerts` | **Air & Routine Alerts** — Honest Phase 1 capability notice explaining server-side threshold alerts and notification scheduling are unavailable (`DEP-05`), plus client-side guidance on checking forecast windows | Guest + Authenticated | Static/client preview only (`DEP-05` `/api/v1/me/alerts` missing in Phase 1) |
| `/settings` | **Account, Profile, Preferences, Privacy & Source Health** — Display name, `en`/`hi` locale, persona/budget/routine/goals defaults, `history_enabled` consent toggle, JSON data export, sign out, truthful account deletion status (`DEP-06`), and live `/api/v1/source-status` inspector | Guest (limited settings + Source Health) / Auth (full profile & preferences) | `GET/POST/PATCH /api/v1/me/profile`, `GET/PUT /api/v1/me/preferences`, `GET /api/v1/me/ai-usage`, `GET /api/v1/source-status` |
| `/auth/login` | **Sign In** — Email/password login + optional Google OAuth CTA (gracefully handles unconfigured provider) + links to signup/reset/guest continuation | Public | Supabase Auth `signInWithPassword` / `signInWithOAuth` |
| `/auth/signup` | **Create Account** — Email/password signup with verification email notice (notes custom SMTP requirement `EXT-03`) + guest mode exit | Public | Supabase Auth `signUp` |
| `/auth/forgot-password` | **Password Reset Request** — Sends password recovery link via Supabase Auth | Public | Supabase Auth `resetPasswordForEmail` |
| `/auth/reset-password` | **Set New Password** — Completes password recovery session from email link | Recovery Session | Supabase Auth `updateUser` |
| `/auth/callback` | **Auth Callback Handler** — Exchanges email verification / OAuth / recovery tokens, handles error query parameters cleanly, redirects to `/` or `/settings` | Public Callback | Supabase Auth PKCE / session exchange |

---

## 5. End-to-End 9-Stage Journey Maps Across Personas & Phase 1 Routes

Every primary user flow is mapped across the 9 mandatory journey stages:
`Trigger -> Entry point -> Context acquisition -> Main decision -> Evidence inspection -> Action -> Confirmation -> Recovery path -> Return condition`

### Journey J1 — Resident Daily Check & Guest First-Run (`resident`, Guest or Returning)
1. **Trigger:** User wakes up or plans the day and wants to know local air conditions without sharing precise GPS or creating an account.
2. **Entry point:** `/` (Today Overview) as Guest or signed-in user.
3. **Context acquisition:** Selects coarse city/area manually via city selector on `/` or `/explore` (e.g., Delhi, Patna, Bengaluru), or grants one-time browser geolocation with explicit consent.
4. **Main decision:** Reads current `AirSummary` card, noting the prominent `MODEL FORECAST` (CAMS ~45 km) or `DEMO — NOT LIVE DATA` pill, plus the top 2–5 daily actions.
5. **Evidence inspection:** Expands provenance drawer/details to verify `source_name`, `data_kind`, `valid_time`, `retrieved_at`, `grid_resolution_km`, and `limitations` (confirming it is not a ground-station CPCB AQI).
6. **Action:** Clicks `View full plan` -> `/plan`, reviews `timing`, `effort`, `cost_band`, and `evidence_ids`; optionally saves an Air Check snapshot or switches to `/saved` (device-local pin).
7. **Confirmation:** Sees visual confirmation toast/badge (`Saved to this device` for guests, or `Saved to cloud history` for signed-in users after `201 Created`).
8. **Recovery path:** If CAMS upstream times out or returns `503`, UI displays stale cached forecast warning or explicitly labelled `DEMO` banner with a `Retry live source` button and safe generic preparedness plan.
9. **Return condition:** Returns next morning or before evening routine; signed-in user retains saved area preferences across refreshes.

### Journey J2 — Outdoor Worker & Rural Farmer Shift Planning (**Imran, 34** & **Ravi, 46** -> `outdoor_worker`)
1. **Trigger:** Regional haze or peak traffic/dust hours approach during a 9–11 hour work shift or field task.
2. **Entry point:** `/` -> `/plan` (or direct bookmark to `/plan`), using low-bandwidth plain-language UI.
3. **Context acquisition:** Selects manual district/city on `/explore` or `/` (no GPS required); chooses Persona = `outdoor_worker`, Budget = `no_cost`, Routine = `outdoor_work`.
4. **Main decision:** Evaluates whether break windows or low-cost exposure-reduction steps are feasible during work hours without losing income.
5. **Evidence inspection:** Checks `/trends` (24–72h CAMS hourly steps) to spot relatively lower-concentration windows, while reading `limitations` reminding them coarse regional forecasts do not capture roadside spikes.
6. **Action:** Marks each suggested action as `completed` or `not_feasible` (with reason code `work_constraint` or `cost`) on `/plan`.
7. **Confirmation:** Action status updates in UI (`PATCH /api/v1/me/actions/{id}` for authenticated users; honest local-session feedback or sign-in prompt for guests).
8. **Recovery path:** If an action feels unrealistic ("stay indoors"), feedback is logged via `not_feasible` (`work_constraint`), and deterministic rules prioritize break-timing/worksite dust steps instead of work cessation.
9. **Return condition:** Checks `/history` weekly report (`M8`) to see action feasibility summary (strictly without fabricated exposure-reduction claims).

### Journey J3 — Household Cook Indoor Smoke & Ventilation Check (**Sunita, 38** -> `household_cook`)
1. **Trigger:** Smoke accumulates during morning/evening cooking, or outdoor air worsens while kitchen ventilation is needed.
2. **Entry point:** `/` -> `/indoor` (Indoor Air Checklist).
3. **Context acquisition:** Completes short, jargon-free questionnaire (`cooking_or_combustion_present`, `visible_smoke`, `ventilation_limited`) alongside Persona = `household_cook` and Budget = `no_cost` or `low_cost`.
4. **Main decision:** Determines how to vent kitchen smoke safely when outdoor air is also elevated (avoiding dangerous "seal all windows" advice during indoor combustion).
5. **Evidence inspection:** Reviews evidence references (`evidence_ids`) and anti-myth notes explaining why plants, incense/fragrance, or ordinary fans do not remove PM2.5.
6. **Action:** Generates conditional plan via `POST /api/v1/plan` with `indoor_context` and adopts immediate zero/low-cost source-control steps (lid usage, cross-ventilation window when outdoor levels dip).
7. **Confirmation:** Receives 2–5 tailored indoor/outdoor actions with clear `effort` and `cost_band` badges; saves plan snapshot if signed in.
8. **Recovery path:** If user lacks clean fuel or exhaust budget, `no_cost` filter suppresses equipment recommendations and highlights feasible ventilation/source-control steps; if outdoor data is unavailable, safe generic indoor ventilation guidance displays clearly.
9. **Return condition:** Returns on high-smoke days or when updating household context on `/indoor`.

### Journey J4 — Working Parent School & Family Routine (**Ananya, 36** -> `caregiver`)
1. **Trigger:** Morning school drop-off and afternoon outdoor play planning during winter/episodic smog.
2. **Entry point:** `/` -> `/plan` -> `/alerts` (or `/explore`).
3. **Context acquisition:** Sets Persona = `caregiver`, Goals = `protect_children`, `safe_commute`, Budget = `low_cost` or `flexible` (no child medical/diagnostic data collected in P0).
4. **Main decision:** Decides timing for school commute and outdoor play, and checks whether automated pollution alerts are available.
5. **Evidence inspection:** Reviews forecast windows on `/trends` and provenance notes; optionally asks the grounded AI Assistant on `/explore` ("Why is PM2.5 higher this morning?") and verifies clickable `evidence_ids`.
6. **Action:** Saves the daily plan snapshot (`/plan` -> `POST /api/v1/me/plans`) and checks `/alerts`.
7. **Confirmation:** Plan snapshot appears in `/history` (`Saved Plans`). On `/alerts`, user sees an honest Phase 1 unavailable notice for automated server-side threshold notifications (`DEP-05`) rather than a fake toggle.
8. **Recovery path:** If AI assistant is disabled (`503` / `ai_enabled: false`) or daily quota is reached (`429`), user receives the deterministic rule-based explanation and continues using `/plan` uninterrupted.
9. **Return condition:** Returns daily before school/evening routines and checks `/history` weekly summary.

### Journey J5 — Student Commuter Mode & Time/Exposure Tradeoff (**Arjun, 21** -> `student_commuter`)
1. **Trigger:** Choosing between walking, cycling, bus, or metro for morning/evening campus commute.
2. **Entry point:** `/explore` or `/map` -> `/plan`.
3. **Context acquisition:** Selects origin city/area manually; chooses Persona = `student_commuter`, Routine = `commute`, Goals = `safe_commute`.
4. **Main decision:** Compares forecast time-of-day windows (`/trends`) and checks `/map` to see if street/station monitors exist near campus.
5. **Evidence inspection:** On `/map`, reads truthful coverage state explaining that live station pins (`DEP-02`) and street-level route concentration data are not available in Phase 1 (`~45 km` CAMS grid only).
6. **Action:** Uses `/plan` to pick practical timing/mask/low-exposure commute habits without false "cleanest route" promises.
7. **Confirmation:** Pins frequently visited campus/home areas in `/saved` (device-local storage with explicit local-only badge).
8. **Recovery path:** If user expected street-by-street AQI map, `/map` explicitly links to `/explore` coarse forecast and documents `DEP-02` gap honestly.
9. **Return condition:** Returns before daily commute peaks or when checking 72-hour forecast shifts on `/trends`.

### Journey J6 — Older Adult Accessible Daily Walk Decision (**Shanti, 72** -> `older_adult`)
1. **Trigger:** Wants to know whether a morning/evening walk is advisable today using simple, large-print language.
2. **Entry point:** `/` -> `/settings` (language/accessibility) -> `/`.
3. **Context acquisition:** Switches locale (`en` / `hi` where translated) or keeps high-contrast large-type layout; selects Persona = `older_adult`.
4. **Main decision:** Reads single clear Today summary card and top 2–3 plain-language actions ("Wait until midday forecast dip" / "Shorter low-effort indoor routine").
5. **Evidence inspection:** Views simple plain-language freshness tag (`Updated 18 mins ago • Model forecast`) without needing to decode complex scatter plots.
6. **Action:** Completes or dismisses walk suggestion; optionally reviews saved checks in `/history` with keyboard/screen-reader navigation.
7. **Confirmation:** Clear non-colour status labels (text + icon + badge) confirm action state and data freshness.
8. **Recovery path:** If user becomes confused during sign-in or loses password, `/auth/forgot-password` -> `/auth/reset-password` or immediate `Continue as Guest` bypass restores full access to core guidance.
9. **Return condition:** Returns daily via saved bookmark; browser preserves chosen coarse city and locale.

### Journey J7 — Scientist / Public-Health Reviewer Provenance & Safety Audit (**Dr Kavya** & **Dr Raghav**)
1. **Trigger:** Audits whether AIRWISE misrepresents coarse model output as CPCB observations or makes unverified clinical claims.
2. **Entry point:** `/explore`, `/map`, `/trends`, `/settings` (Source Health), and `/plan`.
3. **Context acquisition:** Queries any Indian city; inspects `GET /api/v1/air/summary`, `GET /api/v1/source-status`, and `POST /api/v1/plan`.
4. **Main decision:** Verifies strict separation of `observation` vs. `forecast` vs. `demo`, presence of `averaging_period`, `valid_time`, `retrieved_at`, `quality_status`, and `rule_version` + `evidence_ids`.
5. **Evidence inspection:** Inspects Source Health panel in `/settings` and `/explore` showing `open_meteo_cams: available` alongside disabled `cpcb_ogd`, `openaq_v3`, and `imd_weather`, plus `GET /api/v1/me/reports/coverage` when signed in.
6. **Action:** Tests AI Assistant (`/explore`) with out-of-scope medical questions to confirm refusal/non-diagnostic boundaries and citation validation.
7. **Confirmation:** Confirms zero invented CPCB AQI numbers, zero fake station pins, and clear separation of behavioural action counts from exposure claims.
8. **Recovery path:** When upstream CAMS fails, verifies `stale` cache warning or `demo` banner activates immediately without silent blending.
9. **Return condition:** Repeats audit on release candidates and after Phase 2 backend dependencies (`DEP-01..03`) land.

### Journey J8 — Account Lifecycle, Cloud Sync & Privacy Control (All Registered Users)
1. **Trigger:** Guest decides to sync history across devices, or registered user needs to export/clear data or recover password.
2. **Entry point:** `/auth/signup` -> `/auth/callback` -> `/settings` / `/history` (or `/auth/login` / `/auth/forgot-password` -> `/auth/reset-password`).
3. **Context acquisition:** Submits email/password (or optional Google OAuth when enabled via `EXT-02`); verifies email via custom SMTP link (`EXT-03`).
4. **Main decision:** Enables `history_enabled` consent toggle in `/settings`, imports any guest device-local Air Checks (`POST /api/v1/me/air-checks/import`), or exports/clears personal data.
5. **Evidence inspection:** Reviews `/settings` Privacy & Data Controls showing exactly which tables are stored (`profiles`, `user_preferences`, `air_check_history`, `plan_history`, `action_history`, `ai_usage_daily`) and confirms chat transcripts are not saved by default.
6. **Action:** Clicks `Export My Data (JSON)` on `/settings` or `/history`, or `Clear Air Check History`, or `Sign Out`.
7. **Confirmation:** Browser downloads scoped JSON export (`200 OK` from `/api/v1/me/*` reads), or confirms deleted count (`DeleteResultResponse`), or clears session cleanly.
8. **Recovery path:**
   - If email verification or OAuth callback fails -> `/auth/callback` shows clear error explanation and retry/login/guest links.
   - If user requests **Delete Account** -> `/settings` clearly explains that full server-side `auth.users` deletion (`DEP-06`) is not yet exposed by the Phase 1 backend API, while allowing immediate cloud Air Check clearing (`DELETE /api/v1/me/air-checks`) and sign-out rather than faking deletion.
9. **Return condition:** Signed-in user refreshes app across sessions/devices and retains profile, preferences, and immutable history snapshots.
