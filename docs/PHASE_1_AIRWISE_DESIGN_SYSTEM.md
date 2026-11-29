# AIRWISE Phase 1 — Apple-Inspired Design System Specification

**Scope:** Pure frontend visual, typographic, surface, and interaction architecture (`frontend/src/styles/`).  
**Governing Standards:** Apple Human Interface Guidelines (clarity, deference, depth), WCAG 2.2 AA (`>= 4.5:1` body contrast, `>= 3:1` UI controls, `44px` minimum tap targets), and `prefers-reduced-motion` compliance.

---

## 1. Visual Philosophy & Material Model

AIRWISE replaces legacy card-heavy emerald chrome with an **editorial surface hierarchy**:
- **Surfaces lead, shadows whisper:** Primary cards rely on subtle luminance separation (`--color-canvas` -> `--color-surface` -> `--color-surface-sunken`) and hairline borders (`--color-border-subtle`) instead of heavy drop shadows.
- **Warm Alabaster (Light) & Obsidian Slate (Dark):** Eliminates sterile pure-white glare in daylight while keeping dark-mode luminance restrained (`#0b0f0d` canvas, `#131916` surface) with legible forest/mint accents.
- **Zero-flash Appearance Bootstrap:** `frontend/index.html` resolves `localStorage['airwise-theme']` (`light | dark | system`) synchronously before first paint (`data-theme` on `<html>`), synchronized dynamically via `ThemeContext.tsx`.

---

## 2. Semantic Color Tokens (`frontend/src/styles/tokens.css`)

### Light Appearance (`[data-theme='light']`)
| Role | Token | Value | Purpose |
|---|---|---|---|
| Canvas background | `--color-canvas` | `#f5f5f2` | Warm alabaster application backdrop |
| Elevated surface | `--color-surface` | `#ffffff` | Primary reading cards and panels |
| Sunken surface | `--color-surface-sunken` | `#eceee9` | Secondary controls, table headers, callouts |
| Translucent header | `--color-nav-translucent` | `rgba(245, 245, 242, 0.86)` | Sticky frosted glass navigation bar |
| Primary ink | `--color-text-primary` | `#111a16` | Headlines, numeric readings |
| Secondary ink | `--color-text-secondary` | `#43524a` | Guidance descriptions, metadata |
| Tertiary ink | `--color-text-tertiary` | `#5d6d64` | Captions, axis ticks, timestamps |
| Primary action | `--color-interactive-primary` | `#163a2d` | Primary buttons, active navigation state |
| Focus ring | `--color-focus-ring` | `#1b6b4f` | `3px` visible keyboard focus outline |

### Dark Appearance (`[data-theme='dark']`)
| Role | Token | Value | Purpose |
|---|---|---|---|
| Canvas background | `--color-canvas` | `#0b0f0d` | Deep obsidian canvas |
| Elevated surface | `--color-surface` | `#131916` | Card and control containers |
| Sunken surface | `--color-surface-sunken` | `#0e1310` | Recessed strips and neutral wells |
| Primary ink | `--color-text-primary` | `#f1f5f2` | High-legibility foreground text |
| Secondary ink | `--color-text-secondary` | `#b3c1b9` | Supporting narrative and table values |
| Primary action | `--color-interactive-primary` | `#6bc49c` | Accessible emerald accent on obsidian |
| Focus ring | `--color-focus-ring` | `#7ad3ac` | High-contrast keyboard focus outline |

### Concentration Band Tokens (Non-AQI Semantics)
Airwise separates environmental **concentration context** from unverified official CPCB AQI integers. Every band (`lower`, `elevated`, `high`, `very-high`, `unknown`) pairs distinct foreground/background tokens with explicit text labels (never color-only meaning):
- `--color-band-lower-*` (`#e6f3ec` / `#155334` light, `rgba(46, 160, 101, 0.16)` / `#8ee0b5` dark)
- `--color-band-elevated-*` (`#fcf2df` / `#6d470c` light, `rgba(219, 154, 44, 0.17)` / `#f5cb7d` dark)
- `--color-band-high-*` (`#fdede4` / `#7d3312` light, `rgba(222, 112, 56, 0.18)` / `#f9b491` dark)
- `--color-band-very-high-*` (`#fae7ea` / `#7a1c2d` light, `rgba(214, 68, 95, 0.19)` / `#faa8b7` dark)
- `--color-band-unknown-*` (`#ecefe9` / `#44534a` light, `rgba(164, 179, 170, 0.13)` / `#c2cfc7` dark)

---

## 3. Typography & Rhythm (`tokens.css`, `base.css`)

- **System Stack:** `--font-sans: -apple-system, BlinkMacSystemFont, 'SF Pro Text', 'SF Pro Display', 'Inter', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif`
- **Tabular Numerals:** Numeric concentrations, timestamps, and pollutant cells enforce `font-variant-numeric: tabular-nums` via `.tabular` and `.headline-number`.
- **Responsive Type Scale (`rem` with fluid `clamp`):**
  - `--text-metric-xl`: `clamp(2.25rem, 4vw, 3.25rem)` (Headline concentration figure)
  - `--text-display`: `clamp(2rem, 3.2vw, 2.75rem)`
  - `--text-h1`: `clamp(1.5rem, 2.2vw, 2rem)`
  - `--text-h2`: `clamp(1.1875rem, 1.5vw, 1.375rem)`
  - `--text-h3`: `1.0625rem`
  - `--text-body`: `0.9375rem` (baseline legible body size; zero `7px`/`9px` mobile text)
  - `--text-caption`: `0.75rem` (`12px` floor across mobile and desktop)

---

## 4. Layout Grid, Breakpoints & Navigation Architecture

- **Desktop & Tablet (`> 960px`):** Sticky translucent top bar (`height: 64px`) hosting brand mark, 5 single-line primary route pills (`Today`, `Explore & Map`, `Daily Plan`, `Trends & History`, `Saved Places`), city preset selector, Light/Dark switcher, and Settings/Profile pill.
  - Compact desktop rule (`<= 1220px`) hides `.brand-wordmark span` tagline and tightens pill spacing so `1024x768` fits single-row navigation without wrapping or overflow in both English and Hindi.
  - `<= 1120px` collapses `.account-pill-label` to the circular initial badge (`aria-label` preserved).
- **Mobile (`<= 960px`):** Desktop nav hides cleanly; a fixed frosted 5-tab bottom navigation bar (`padding-bottom: max(6px, env(safe-area-inset-bottom))`) provides thumb-reachable route navigation, with bottom padding clearance on `.main-stage` and `.site-footer`.
- **Container Constraints:** `--container-max: 1200px`, `--container-reading: 720px`, `--touch-target-min: 44px`.

---

## 5. Elevation, Radius & Motion

- **Radii:** `--radius-xs: 6px`, `--radius-sm: 10px`, `--radius-md: 14px`, `--radius-lg: 20px`, `--radius-pill: 9999px`.
- **Motion:** `--ease-standard: cubic-bezier(0.2, 0.8, 0.2, 1)`, `--duration-fast: 140ms`, `--duration-normal: 220ms`, automatically collapsed to `0.01ms` under `@media (prefers-reduced-motion: reduce)`.
