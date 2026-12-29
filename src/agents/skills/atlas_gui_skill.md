# ATLAS GUI & UX Design Skill (`atlas_gui_skill.md`)

## 1. Design Taste & Mood — ATLAS Style DNA
**Core Essence (5 Words):** *Warm Stone. Deep Obsidian. Quiet Mercury.*

Follow a **Sculptural Monochrome Editorial** aesthetic. The mood is calm, tactile, authoritative, and restful on the eyes — never generic "AI SaaS."

- **Palette (Strict Monochrome + Warm Neutral):**
  - **Light Surfaces:** Warm archival stone / alabaster (`#F3F2EE` to `#E4E2DC`), never harsh sterile `#FFFFFF` page backgrounds. Elevated panels use warm alabaster (`#FAF9F6` / `#F3F2EE`) with subtle `1px solid` warm-stone or silver hairlines (`var(--hairline)`).
  - **Dark Surfaces:** Deep obsidian / black galaxy (`#030406` to `#0B0D12`) with subtle silver starlight or smoked glass (`rgba(255, 255, 255, 0.06)`).
  - **Typography Ink:** Warm charcoal (`#141518`) on light surfaces, crisp alabaster (`#F4F4F6`) on obsidian dark surfaces, muted slate/stone (`#64748B` / `#94A3B8`) for secondary labels.
  - **Restraint Rule:** ZERO neon accents, ZERO rainbow gradients, and ZERO colorful generic SaaS badges. Only use understated muted semantic indicators where economic risk severity strictly requires distinction (never flashy neon glow).
- **Materiality & Depth:**
  - Contrast matte paper stillness with dense, studio-lit obsidian, brushed silver hairlines (`rgba(255, 255, 255, 0.14)`), and crisp white rim highlights.
  - Reserve sculptural "liquid chrome / molten mercury" accents strictly as rare hero focal points — **NEVER repeat literal drips across ordinary cards, lists, inputs, or buttons.** Liquid fluidity is a quiet signature mood, not an effect slapped onto every element.
- **Layout & Editorial Restraint:**
  - Typography: `Space Grotesk` for display headings, `Inter` for English body, `Cairo` for Arabic RTL body.
  - Generous breathing room, single-row pill controls, clear visual hierarchy, and real visual micro-indicators instead of cramped boxes full of explanatory paragraphs.
- **Performance & Motion:**
  - Keep motion weighty, subtle, and strictly event-driven (hover/focus/pointer transitions, `0.18s–0.28s cubic-bezier(0.22, 1, 0.36, 1)`).
  - NEVER add heavy continuous background animation loops, bouncing elements, or noisy GPU shaders.
- **Icons Only (STRICT ZERO-EMOJI POLICY):**
  - NEVER render Unicode emojis anywhere in HTML templates, CSS content, JavaScript strings, tooltips, buttons, or alerts. Use clean inline monochrome SVG paths (`stroke="currentColor"`) or minimal typographic pills.

## 1B. Canonical Small KPI / Metric Card Pattern (Obsidian Starlight Monochrome)
Every small KPI, stat, counter, or summary card row across ATLAS (Admin Panel, Overview, Analytics, Market Indexes, Track Record, Org Portal, and any newly added dashboard metrics) MUST use the shared `.atlas-kpi-grid` + `.atlas-kpi-card` system defined in `apps/web/static/web/css/studio.css` (and globally wired to pointer-tracked spotlight in `core.js`):

- **Required Semantic Markup:**
  ```html
  <section class="atlas-kpi-grid">
    <article class="atlas-kpi-card">
      <div class="kpi-head">
        <span class="kpi-title">Metric Label</span>
        <span class="kpi-badge">Context</span> <!-- or kpi-badge--bright for primary/highlighted state -->
      </div>
      <div class="kpi-num">25</div> <!-- add kpi-num--compact for multi-token strings -->
      <div class="kpi-foot">Supporting detail line</div>
    </article>
  </section>
  ```
- **Visual Spec (Learned Canonical Standard):**
  - Surface: Obsidian gradient (`linear-gradient(170deg, #0b0d12 0%, #040507 100%)`) layered with subtle pointer-tracked radial spotlight (`--mx`, `--my`) and faint static starlight flecks (`::before`, never continuous animation loops).
  - Bevel & Elevation: `border-radius: 20px`, hairline `1px solid rgba(255, 255, 255, 0.11)`, brushed chrome top bevel `border-top-color: rgba(255, 255, 255, 0.28)`, shadow `0 18px 34px -14px rgba(0, 0, 0, 0.36)`, hover lift `translateY(-3px)`.
  - **Strict Monochrome Numbers & Alert States:** NEVER color KPI numbers green (`var(--emerald)`), orange (`var(--amber)`), or red (`var(--crimson)`). All `.kpi-num` figures stay crisp `#ffffff` with `font-variant-numeric: tabular-nums`. When an alert count is `> 0`, add `.is-alert` (crisp white top bevel `rgba(255, 255, 255, 0.65)`) and `.kpi-badge--bright` (`#f4f4f6` pill with `#08090c` text) — strictly monochrome!
  - Responsive Grid: 4 columns desktop -> 2 columns `<= 920px` -> 1 column `<= 540px`.
  - Spotlight Interactivity: Already delegated globally in `ATLAS_CORE.initKpiSpotlight()` for all `.atlas-kpi-card` and `.metric-tile` elements — never attach duplicate per-card listeners.

## 1C. Canonical Chart Shell, Neon Data Series & Mandatory Ask AI Button (`.atlas-chart-shell`)
Every Chart.js or SVG data visualization across ATLAS (Overview, Country Analytics, Market Indexes, Admin Data Science, and any newly added charts) MUST follow the canonical Obsidian Starlight Chart Shell + Neon Series + Ask AI standard:

- **Obsidian Starlight Container (`.atlas-chart-shell` / `.atlas-chart-shell.is-compact`):**
  - Surface: Obsidian gradient (`linear-gradient(175deg, #0a0c10 0%, #040507 100%)`) with dual radial highlights, `border-radius: 24px` (`20px` compact), brushed chrome top bevel `border-top-color: rgba(255, 255, 255, 0.28)`, static starlight dots (`::before`), dark glass hover tooltips (`ATLAS_CORE.chartDarkTooltip()`), and subtle dark gridlines (`ATLAS_CORE.chartDarkScale()`).
  - Bottom Insights: Replace any light yellow (`#FFFBEB`) callout strips with `.insight-panel` smoked obsidian glass and `.micro-facts` / `.fact-chip` summary chips.
- **Neon Series Palette on Dark Obsidian Canvas (`ATLAS_CORE.CHART_NEON`):**
  - While surrounding page cards and KPI numbers stay strict monochrome, **chart data lines, bars, and glowing series** MUST use crisp luminous neon accents on the obsidian chart stage:
    - **Neon Electric Blue (`#38BDF8`)**: GDP growth, primary benchmark history, active engagement, cash buffer.
    - **Neon Vivid Green (`#22FF88`)**: Positive surplus, import reserves, wheat/commodities, healthy retention, lower inflation bound, current-year highlight.
    - **Neon Luminous Orange (`#FF7A1A`)** / Amber (`#FFB020`): Inflation, unemployment, public debt, deficits, forecast horizon bars, high drop-off friction, gold.
  - Global `ATLAS_CORE.chartNeonGlowPlugin` automatically adds subtle neon luminance (`shadowBlur`) without animation loops.
- **Mandatory Signature Ask AI Button on Every Chart:**
  - EVERY chart MUST include ATLAS's signature sparkling `.ai-btn-wrapper` / `<button class="ai-btn ai-btn-sm" data-en-idle="Ask AI" data-en-busy="Thinking" data-ar-idle="اسأل الذكاء" data-ar-busy="جاري التحليل">` (never a plain grey button!) paired with a `.chart-ai-box` drawer wired to `ATLAS_CORE.explainAnyChart(...)` so users can ask ATLAS AI (`gemini-3.6-flash`) to explain any chart in English or Arabic.
- **Ask ATLAS AI Chat Studio (`/wallet/ask/`) Rule:**
  - Preserve the **Cosmic Blue & Black Galaxy Studio** (`.studio-shell`, Cosmic Blue / Pure B&W mode toggle, static resize-drawn `#studioStars` canvas, authentic `#atlas-logo-blue` / `#atlas-logo-bw` emblem, docked Dictionary rail).
  - Inside the chat prompt composer (`.composer-box`), keep a **minimal circular arrow submit button (`.send-arrow-btn`)** with an SVG arrow icon — NEVER put a redundant `"Ask AI"` text button next to an input whose placeholder already says `"Ask ATLAS AI..."`.

## 2. Mobile-First & Responsive Guardrails (375px to 1440px)
- Every top bar, card header, button cluster, and pill row MUST use `flex-wrap: wrap` so elements never clip, overlap, or cause horizontal overflow on 375px iPhone/Android viewports.
- Never let sticky or fixed headers overlap body content or interactive controls; ensure adequate top offset and safe `z-index` layering.
- Collapsible drawers, bars, and modals MUST expose BOTH a clear close button targeting ONLY that exact component AND a reachable reopen control. Never wire a close button to a different component's handler.
- Tables MUST sit inside `.table-wrap` with horizontal scroll safety on narrow screens.

## 3. Bilingual English (LTR) & Arabic (RTL) Requirements
- NEVER use Jinja syntax like `{{ _('...') }}` inside Django templates — ATLAS uses Django templates (`apps/web/templates/web/*.html`) with `ATLAS_CORE.lang === "ar"` runtime localization in JS.
- Use CSS logical properties (`margin-inline-start`, `margin-inline-end`, `border-inline-start`, `padding-inline`) instead of hardcoded `left`/`right` margins wherever directional alignment matters.
- Subscribe to `window.addEventListener("atlas:lang", ...)` whenever adding visible copy so switching between English and Arabic updates seamlessly without page reload.

## 4. Grounded Data Integrity, Presentation-Only Style Scope & Feature Flags
- **Presentation-Only Rule for Style Upgrades (`ui_only: true`):**
  - Change **ONLY the visual presentation** (CSS, surfaces, Warm Stone / Deep Obsidian / Quiet Mercury palette, typography, spacing, borders, layout polish) of the single requested component.
  - **NEVER modify any backend Python file** (`apps/api/*.py`, `src/**/*.py`, routers, services, schemas, or models).
  - **PRESERVE 100% of existing functionality:** NEVER remove, rename, or alter existing DOM `id="..."` hooks, `onclick`/`oninput`/`onchange` handlers, JS method names, API endpoint URLs, request payloads, or data bindings.
- Apply style and UX upgrades **one component at a time** — keep every PR tightly scoped to the requested component without rewriting unrelated sections of the page.
- NEVER fabricate mock prices, placeholder macro figures, or fake charts. Every UI metric, badge, or visualization MUST bind strictly to existing verified ATLAS REST endpoints (`/api/forecast/multi-horizon/{iso}`, `/api/trust/track-record`, `/api/indexes/live`, `/api/globe/risk-data`, `/api/nowcast/history/{iso}`, etc.).
- Escape all API-sourced strings rendered via `innerHTML` using `ATLAS_CORE.esc(str)` (NEVER call bare `esc()` unless defined in that file).
- Wrap major autonomous UI additions in a `FeatureFlag` check using `ATLAS_CORE.flagEnabled("my_flag_key", true)` (or `ATLAS_CORE.flags.my_flag_key`, backed live by `window.ATLAS_CONFIG.feature_flags`) so Platform Admin can disable any release instantaneously without waiting for redeploy.
- **Exact `ATLAS_CORE` Public API (NEVER invent nonexistent helpers or JSON keys):**
  - Available globals on `ATLAS_CORE`: `ATLAS_CORE.lang` (`"en"` or `"ar"`), `ATLAS_CORE.api(path, opts)`, `ATLAS_CORE.esc(val)`, `ATLAS_CORE.flagEnabled(key, true)`, `ATLAS_CORE.flags`, `ATLAS_CORE.toast(msg)`, `ATLAS_CORE.chartDarkTooltip()`, `ATLAS_CORE.chartDarkScale()`, `ATLAS_CORE.explainAnyChart(opts)`, `ATLAS_CORE.aiBtnMarkup(opts)`.
  - Always inspect the existing template's real API payload keys (for example, `mh.midas_realtime_gdp.proxies_used` with `px.proxy` and `px.gdp_impact_pp`, NEVER guessed keys like `mh.proxies` or `p.contribution`).
