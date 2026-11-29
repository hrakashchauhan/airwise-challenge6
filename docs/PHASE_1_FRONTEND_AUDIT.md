# AIRWISE Phase 1 — Baseline Frontend UX & Engineering Audit

**Audit Date:** 2026-11-29  
**Baseline Commit:** `67cb714` (`origin/main`)  
**Audited Scope:** `frontend/` (`package.json`, `index.html`, `src/style.css`, `src/api.ts`, `src/supabase.ts`, `src/types.ts`, `src/ui/App.tsx`, `src/ui/AccountSection.tsx`)

---

## 1. Baseline Build & Test Measurements

| Metric | Baseline Measurement | Phase 1 Target |
|---|---|---|
| Type-check (`npm run typecheck`) | Pass (`0` errors) | Pass (`0` errors, strict TS) |
| Automated tests (`npm test`) | `2` files, `13` tests passing | `5+` files, `40+` tests covering all 20 critical & negative journeys |
| HTML entry (`dist/index.html`) | `0.54 kB` (`0.36 kB` gzip) | Flash-free Light/Dark theme bootstrap |
| CSS bundle (`dist/assets/*.css`) | `28.04 kB` (`6.69 kB` gzip) | Tokenized Light/Dark semantic CSS |
| JS bundle (`dist/assets/*.js`) | **`509.62 kB` single chunk** (`145.78 kB` gzip) — triggers Vite `>500 kB` warning | Code-split routes & vendor chunks; `< 250 kB` initial app bundle, `0` chunk warnings |

---

## 2. Critical UX, Visual & Engineering Defects Identified in Baseline

1. **Monolithic Single-Component Architecture:** `src/ui/App.tsx` packs 1,685 lines of state, API orchestration, navigation, and 6 tab views into one file, paired with a minified-style 44-line `src/style.css` littered with hardcoded hex literals (`#768178`, `#fff6e5`, `#838e85`).
2. **Zero URL Routing or Deep-Link Support:** Navigation relies on an in-memory `useState<Tab>('overview')`. Browser Back/Forward buttons do not work, deep links (`/plan`, `/trends`, `/settings`, `/auth/login`) fail, and OAuth/password-recovery callbacks cannot restore an intended destination.
3. **Sub-Legible Mobile Micro-Typography & Cramped Touch Targets:** Mobile styles (`@media(max-width:760px)`) shrink navigation labels to **`7px`**, metadata to **`8px`**, and body/buttons to **`9px`**, with 6 cramped bottom tabs—violating Apple HIG legibility standards and WCAG 2.2 AA touch/readability guidance.
4. **No Dark Appearance Support:** `style.css` hardcodes light greens and white cards without semantic surface/text tokens or `prefers-color-scheme` support.
5. **Chatbot-Tab Prominence:** `Ask AIRWISE` with a sparkle icon sits in top-level primary navigation despite runtime AI being disabled by default (`OPENAI_CHAT_ENABLED=false`), distracting from deterministic daily decision support.
6. **Under-Exposed Verified Backend Capabilities:**
   - `POST /api/v1/plan` already supports `routine[]`, `goals[]`, and `time_of_day`, and `PUT /api/v1/me/preferences` persists `routine` and `goals`, yet the baseline UI hardcodes routines from persona and hides `goals` and `time_of_day`.
   - `GET /api/v1/air/forecast` supports `hours=3..72`, yet the baseline UI hardcodes `hours=24` and renders 6 small text boxes with no time-series chart or accessible data table.
   - `POST/PATCH /api/v1/me/actions` supports `not_feasible` with `reason_code`, `GET /api/v1/me/air-checks/{id}` and `GET /api/v1/me/plans/{id}` support snapshot inspection, `GET /api/v1/me/ai-usage` reports daily quota, and `E001`–`E011` have rich publisher/URL provenance—none of which were surfaced cleanly.
7. **Incomplete Location Exploration, Map, Saved Places & Alerts Surfaces:**
   - City search uses a `95px–130px` `<datalist>` input with no clear button, no recent searches, no custom coordinate entry, and no empty-results feedback.
   - No geographic airshed/reference map, no Saved Places workflow, and no transparent Alerts status screen exist.
8. **Incomplete Authentication UX:**
   - Missing Show/Hide password toggle, missing Google OAuth (`signInWithOAuth` PKCE) initiation and callback error handling, missing dedicated auth routes with safe `returnTo` redirect validation, and unconfirmed destructive `Clear checks` actions.
9. **Race Conditions on Rapid Location Switching:** `api.summary` and `api.forecast` create internal timeout `AbortController`s per request but accept no caller `AbortSignal`, allowing delayed responses from a previous city selection to overwrite a newer city selection.
