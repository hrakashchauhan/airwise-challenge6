# AIRWISE Phase 1 — Microcopy & Interaction Inventory

**Scope:** Consumer-facing language rules, bilingual English/Hindi (`en` / `hi`) coverage, provenance truthfulness copy, and interactive UI state contracts (`frontend/src/domain/i18n.ts`, `src/pages/*`, `src/components/*`).

---

## 1. Voice, Provenance & Truthfulness Rules

1. **Calm & Concrete Over Alarmist:** Copy avoids fearmongering, medical diagnosis claims, or vague imperatives ("Stay safe!"). Action cards explain *why* and *when* in practical everyday terms (commute timing, kitchen smoke exhaust, zero-cost damp dusting).
2. **Strict Source Attribution:**
   - **Model forecasts (`Open-Meteo CAMS Global`):** Explicitly labelled `MODEL FORECAST`, noting `~45 km model grid`, `3-hour base run`, and non-equivalence to CPCB ground monitors or official Indian CPCB National AQI.
   - **Station observations:** Only marked `STATION OBSERVATION` when backend returns `record_type === 'observation'`. Never synthesized in Phase 1.
   - **Demo / Offline fallback:** Always displays `DEMO — NOT LIVE DATA` and `"AIRWISE API unavailable"` (never `"API connected"`).
3. **Zero Internal Jargon in UI Copy:** Error banners, explainer answers, and settings labels avoid raw markdown backticks, internal SQL table names, or unformatted stack details.
4. **Honest Missing Data:** Unmeasured indoor air explicitly states `"Indoor air has not been measured"` (`Unmeasured indoors`); missing numeric pollutants render `"Unavailable"`, never `"0"`.

---

## 2. Core Surface Copy & Bilingual Inventory (`en` / `hi`)

| Surface | English (`en`) Key Copy | Hindi (`hi`) Equivalent (`src/domain/i18n.ts`) | Interaction / Contract |
|---|---|---|---|
| Primary Nav (5 items) | `Today`, `Explore & Map`, `Daily Plan`, `Trends & History`, `Saved Places` | `आज`, `स्थान और मानचित्र`, `दैनिक योजना`, `रुझान और इतिहास`, `सहेजे गए स्थान` | Single-line `RouteLink` with `aria-current="page"` |
| Settings Entry | `Settings` | `सेटिंग्स` | Opens `/settings` profile & preferences |
| Utility Mode Control | `Data mode:` (`Live API` / `Demo fixture`), `Refresh` | `डेटा मोड:` (`लाइव API` / `डेमो उदाहरण`), `रीफ़्रेश` | Switches live/demo mode; announces updates via live status |
| First-Visit Welcome | `Your day, understood—with clarity you can trust.` | `आपका दिन, स्पष्ट और भरोसेमंद हवा जानकारी के साथ।` | Guest-first card with `Explore locations`, `Use my location`, `Continue as guest` |
| Selected Area Actions | `Save this air check`, `Pin place`, `Use my location`, `Change location` | `यह एयर चेक सहेजें`, `स्थान पिन करें`, `मेरा स्थान उपयोग करें`, `स्थान बदलें` | Browser geolocation requested only on explicit click |
| Plan Section | `Your next actions`, `A practical plan for <city>`, `A quick indoor-air check` | `आपके अगले कदम`, `दैनिक योजना: <city>`, `घर के भीतर हवा की त्वरित जांच` | Deterministic filtering + indoor conditional alert |
| Settings Appearance | `Your preferences, your choice`, `Color appearance`, `Interface language` | `आपकी प्राथमिकताएं, आपकी पसंद`, `रंग थीम`, `इंटरफ़ेस भाषा` | Persists theme (`light`/`dark`/`system`) and `<html lang="en|hi">` |
| Auth Screens | `Welcome back`, `Continue with Google`, `OR WITH EMAIL`, `Continue in guest mode` | English-clear auth form preserving bilingual nav & footer | Validates email/password inline; `Show`/`Hide` password toggle; prevents duplicate submits |

---

## 3. Critical Interaction Contracts & Recovery States

| Interaction | Expected UI Response | Accessible Feedback & Recovery |
|---|---|---|
| **Rapid city switch** | Previous in-flight requests aborted cleanly via `AbortController` (`AirContext.tsx`) | Only latest city summary/forecast/plan commits to UI state |
| **Backend offline in Live mode** | Transitions cleanly to labelled Demo fixture with red recovery banner (`Retry` button) | `"Could not reach the AIRWISE backend service. Showing the labelled demo state."` |
| **Geolocation denied / unavailable** | Non-blocking warning banner with manual preset guidance (`Explore & Map`) | Existing active city preserved untouched; zero infinite spinners |
| **Ask AIRWISE explainer** | Lives inside collapsible `EvidenceExplainerDrawer` (`Questions about this reading or its limitations`) | In Demo/unconfigured AI mode returns deterministic explanation + cited evidence IDs (`E001`–`E011`) |
| **Clear history / Reset plan** | Opens modal `ConfirmDialog` with Tab/Shift+Tab focus trap & Escape restore | Requires explicit confirmation before deleting local/cloud snapshots |
| **Saved Places (`DEP-04`)** | Add/remove/set-primary works immediately on browser `localStorage` | Explicit banner informs user: `"Stored on this browser only... Phase 2 (DEP-04)"` |
| **Alerts (`DEP-05`)** | Displays explicit inactive status page on `/alerts` | Never exposes fake threshold/email toggles while notification delivery is absent |
| **Account Erasure (`DEP-06`)** | Displays clear local-history deletion + Sign out boundary notice in `/settings` | Never exposes a fake server account-delete button |
| **Sign-out cleanup** | Wipes in-memory user profile, cloud air checks, cloud plans, and 7-day report | Keeps guest/device air checks separated in `localStorage` |
