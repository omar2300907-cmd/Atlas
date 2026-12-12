# ATLAS GUI & UX Design Skill (`atlas_gui_skill.md`)

## 1. Visual Design System & Brand Identity
- **Aesthetic Language:** Neo-Brutalist Editorial Cyclorama paired with Liquid Glass surfaces (`apps/web/static/web/css/studio.css`).
- **Color Palette:**
  - Warm Editorial Canvas: `#ECEAE4` / `#D5D1CA`
  - Pure Studio Cards: `#FFFFFF` with subtle `1px solid var(--hairline)` borders and `14px-18px` radius
  - Obsidian Contrast Accents: `#0D1117` / `#0E1116`
  - Semantic Signals: Ocean `#0095D9` (neutral/accent), Emerald `#138A63` (positive/accurate), Amber `#D97706` (watch/recalibrated), Crimson `#DC2626` (critical/high stress)
- **Typography:** `Space Grotesk` for display headings, `Inter` for English body, `Cairo` for Arabic RTL body.
- **Icons Only (STRICT ZERO-EMOJI POLICY):** Never render Unicode emojis anywhere in HTML templates, CSS content, JavaScript strings, tooltips, buttons, or alerts. Use clean inline monochrome SVG paths (`stroke="currentColor"`) or text pills.

## 2. Mobile-First & Responsive Guardrails (375px to 1440px)
- Every top bar, card header, button cluster, and pill row MUST use `flex-wrap: wrap` so elements never clip, overlap, or cause horizontal overflow on 375px iPhone/Android viewports.
- Never let sticky or fixed headers overlap body content or interactive controls; ensure adequate top offset and safe `z-index` layering.
- Side drawers and modals MUST always expose a clear, reachable close control (`aria-label="Close"`).
- Tables MUST sit inside `.table-wrap` with horizontal scroll safety on narrow screens.

## 3. Bilingual English (LTR) & Arabic (RTL) Requirements
- Use CSS logical properties (`margin-inline-start`, `margin-inline-end`, `border-inline-start`, `padding-inline`) instead of hardcoded `left`/`right` margins wherever directional alignment matters.
- Subscribe to `window.addEventListener("atlas:lang", ...)` whenever adding visible copy so switching between English and Arabic updates seamlessly without page reload.

## 4. Grounded Data Integrity & Feature Flags
- NEVER fabricate mock prices, placeholder macro figures, or fake charts. Every UI metric, badge, or visualization MUST bind strictly to existing verified ATLAS REST endpoints (`/api/forecast/multi-horizon/{iso}`, `/api/trust/track-record`, `/api/indexes/live`, `/api/globe/risk-data`, `/api/nowcast/history/{iso}`, etc.).
- Escape all API-sourced strings rendered via `innerHTML` with an HTML escaper (`esc()`) to prevent XSS.
- Wrap major autonomous UI additions in a `FeatureFlag` check so Platform Admin can disable any release instantaneously without waiting for redeploy.
