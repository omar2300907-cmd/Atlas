# ATLAS Site-Wide & 3D Globe Speed Optimization Design

- **Date:** 2026-12-16
- **Repo / Live Site:** `D:\graduation\Atlas` (`https://atlasecon.tech`)
- **Status:** Ready for User Approval (Builder Check Passed)

---

## 1. Intent & Why

Users experience noticeably slow loading on ATLAS — especially on `/globe/` (the 3D World Crisis Globe) and when navigating between workspace pages. The user initially asked whether migrating the frontend to React would shrink code size and speed up the site, then clarified that **pure real-world speed is what matters** (no framework preference) and that `/globe/` feels slowest.

Empirical profiling against live `https://atlasecon.tech` and the local codebase proved that ATLAS's custom HTML/CSS/JS is already compact over gzip (`studio.css` 11 KB, `core.js` 12.2 KB, `wallet_ask.html` 12 KB, `landing.html` 24.9 KB). Migrating to React would *increase* initial JS overhead and break the Autonomous Cloud Engineer workflow without solving the actual causes of slowness.

### Measured Live Baseline Bottlenecks
1. **60-second static cache expiry (`atlas/settings.py`)**: WhiteNoise runs with `CompressedStaticFilesStorage` and no `WHITENOISE_MAX_AGE` (default = **60s**). Every minute, browsers discard and re-download `globe.gl.min.js` (404 KB gzip / ~2.55s), `d3.min.js` (90 KB gzip / ~0.42s), `chart.umd.min.js` (68 KB gzip / ~1.03s), `countries.geojson` (205 KB gzip), and multi-megabyte globe textures.
2. **Forced 3.4-second artificial lock on `/globe/` (`atlas_loader.js`, `globe.html`)**: `atlas_loader.js` sets `FULL_CYCLE_MIN_MS = 3400` and forces a full 395-triangle animation lock on every visit to `/globe/`, even if WebGL and data finish loading sooner.
3. **Oversized `/api/globe/risk-data` payload (`v2_engines.py`)**: Returns **680 KB gzip (~3–4 MB raw JSON, ~1.03s)** with `Cache-Control: None`, sending full English + Arabic multi-paragraph stories (`story_2000_2026_*`, duplicated into `inside_story_*`), timelines, news, and top-25 duplicated `hotspots` for all 222 countries at once. Four pages (`globe.html`, `overview.html`, `analytics.html`, `trust.html`) all fetch this full 680 KB payload even when they only need a summary, one country, or `mlops_status`.
4. **Heavy raw globe textures, dense polygons, unused eager `d3.min.js`, and sequential waterfall (`globe.html`, `globe_vasturiano.js`)**:
   - Initial mount downloads **1.95 MB** of unoptimized JPG/PNG textures (`earth-night.jpg` 698 KB + `night-sky.png` 883 KB + `earth-topology.png` 369 KB; switching to Blue Marble adds `earth-blue-marble.jpg` 1.43 MB).
   - `countries.geojson` (**819 KB raw / 205 KB gzip**) does not even *start* downloading until `/api/globe/risk-data` finishes.
   - `d3.min.js` (**273 KB raw / 90 KB gzip**) loads eagerly on every `/globe/` visit solely for `d3.geoCentroid()` and the rare non-WebGL fallback.
5. **Site-wide unnecessary asset loading (`base_app.html`)**: `chart.umd.min.js` (201 KB raw) loads on all 15+ workspace pages even though only 4 pages use Chart.js; `galaxy_card.css` + `galaxy_card.js` load on all pages even though only 5 pages use `.atlas-3d-stage`; `i18n_full.js` (72.7 KB raw) loads synchronously on English visits before Arabic is selected; `landing.html` and `base_app.html` also have manual `?v=N` version drift.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- Eliminate 60-second static cache expiry while guaranteeing automatic cache-busting on every deploy.
- Cut `/globe/` cold load from ~5–7s down to ~1.2–1.8s, and repeat `/globe/` load to <0.5s, with noticeably smoother 3D globe rotation and hover interaction.
- Shrink initial API payloads across `/globe/`, `/app/` (Overview), `/analytics/`, and `/trust/` by >90% while preserving 100% of existing data and features.
- Replace the 395-triangle boot lock **on `/globe/` only** with a clean monochrome spinning circle inside the globe viewport that hides immediately once the 3D globe is ready (keeping the 395-triangle animation intact for the rest of the website).
- Load `chart.umd.min.js`, `galaxy_card.*`, `i18n_full.js`, and `d3.min.js` only where and when they are actually needed.

### Non-Goals
- Rewriting the frontend to React, Vue, Next.js, or an SPA router.
- Removing the 3D Globe on mobile phones or dropping any of the 222 countries, trade arcs, hotspots, 2000–2026 time slider, Voices From Inside, or EN/AR translation features.
- Changing database models or adding migrations.
- Adding new pip or npm runtime packages (Pillow with WebP support is already installed locally in `.venv` to generate static WebP assets committed to the repo).
- Changing the visual design system (Obsidian Starlight KPI cards, Neon Chart shells, Cosmic Galaxy Ask ATLAS AI studio, or 3D Globe appearance).

### Anti-Goals (Failure Conditions)
- **Stale cached assets after deployment**: users must never get stuck with outdated CSS/JS after a push to `main`.
- **Breaking backward compatibility or tests**: `GET /api/globe/risk-data` without query parameters must keep returning the exact existing full payload schema so all existing tests (`apps/platform_core/tests.py`, `apps/platform_core/tests_autonomous.py`, `apps/realtime/tests.py`, `apps/warehouse/tests.py`) and external callers keep working unmodified.
- **Broken Django test execution without `collectstatic`**: WhiteNoise storage must NOT switch to `CompressedManifestStaticFilesStorage` (which fails `python manage.py test` when `staticfiles/` manifest is absent and breaks hardcoded JS `/static/...` paths).
- **Broken Arabic (`ar`) language switching** when `i18n_full.js` is lazy-loaded, or missing country stories/timelines/news when clicking countries on `/globe/` or `/analytics/`.
- **Any emoji characters** introduced in templates, JS, CSS, or Python (`ZERO_EMOJI_OK` enforced).
- Staging or modifying the untracked `ATLAS_MIU_Technical_Document.pdf`.

---

## 3. Constraints

- **Stack:** Django 5 + Django Ninja + WhiteNoise (`whitenoise.storage.CompressedStaticFilesStorage`) + Gunicorn behind Caddy reverse proxy on Azure VM (`68.210.144.41`, `https://atlasecon.tech`).
- **Deployment pipeline:** Pushing to `origin/main` triggers `.github/workflows/deploy-azure-vm.yml`, which runs `scripts/update_atlas.sh` (`git pull --ff-only`, `migrate --noinput`, `collectstatic --noinput`, `systemctl restart atlas-web.service`) followed by `scripts/smoke_check_live.py` (which auto-reverts if `/api/health`, `/`, `/pricing/`, `/api/billing/plans`, or auth-gating on `/app/`, `/globe/`, `/admin-panel/` fails).
- **Backward compatibility with Autonomous Cloud Engineer:** HTML/CSS/JS templates remain standard Django templates under `apps/web/`.
- **Offline/asset self-containment:** All vendor JS, textures, and GeoJSON stay locally hosted under `apps/web/static/web/` (no external CDN dependencies for core assets).

---

## 4. Approaches Considered

| Approach | Summary | Trade-offs |
|---|---|---|
| **A. Caching & Lazy-Loading Only** | Fix WhiteNoise 1-year caching, conditionally load `chart.umd.min.js` and `i18n_full.js`, parallelize GeoJSON + API fetch, shorten loader wait. | Smallest diff; repeat visits become instant (~0.1–0.3s), but first-ever `/globe/` load still downloads 1.95 MB textures, 819 KB GeoJSON, and 680 KB gzip JSON. |
| **B. Full Site + 3D Globe Overhaul *(Chosen)*** | Everything in A, **plus** split `/api/globe/risk-data` into `?lite=1` (~35 KB gzip) + on-click `/api/globe/country/{iso3}` (~3 KB), convert globe textures to WebP (~80% smaller), simplify `countries.geojson` into `countries_lite.geojson` (~70% smaller + fewer WebGL vertices), drop eager `d3.min.js`, parallelize globe boot, and replace `/globe/`'s 395-triangle lock with an instant spinning circle overlay. | Slightly more moving parts (one new detail endpoint + pre-generated WebP/GeoJSON assets), zero visual downgrade, cuts both cold and warm `/globe/` loads dramatically and speeds up `/app/`, `/analytics/`, and `/trust/` simultaneously. |
| **C. Full Overhaul + 2D Mobile Default** | Everything in B, plus replacing the 3D Globe with a 2D map by default on mobile phones with a toggle to 3D. | Fastest on low-RAM phones, but sacrifices the 3D Globe wow-factor on mobile demos. |

**User Decision:** Chose **Approach B**, and explicitly requested removing the 395-triangle loader on `/globe/` only (keeping it for the rest of the website) and replacing it on `/globe/` with a spinning circle that stays visible until the 3D Globe is ready.

---

## 5. Detailed Design

### Pillar 1: Long-Term Static Caching & Automatic Cache-Busting
- **WhiteNoise TTL (`atlas/settings.py`)**:
  - Keep `whitenoise.storage.CompressedStaticFilesStorage` (safe for `manage.py test` and JS asset strings).
  - Set `WHITENOISE_MAX_AGE = 31536000 if not DEBUG else 0` (1 year in production so browsers stop re-downloading static files every 60 seconds; 0 in local debug mode so edits show immediately).
  - Configure `WHITENOISE_IMMUTABLE_FILE_TEST` (or keep standard `max-age=31536000` with query version busting — builder call on exact WhiteNoise hook as long as `Cache-Control: public, max-age=31536000` is returned on `/static/*` in production).
- **Automatic Static Version Token (`atlas/settings.py` + `apps/web/views.py`)**:
  - Compute `ATLAS_STATIC_VERSION` once at Django startup (e.g., from `git rev-parse --short=8 HEAD` if available, falling back to an env var or static-dir mtime/build constant — never failing if `.git` is missing).
  - Expose `"static_ver": dj_settings.ATLAS_STATIC_VERSION` in `_base_context(active_page)` inside `apps/web/views.py`.
  - Update `base_app.html`, `landing.html`, `globe.html`, and `country_brief.html` (and any other template linking ATLAS-authored CSS/JS) to use `?v={{ static_ver }}` on all ATLAS-authored mutable files (`studio.css`, `core.js`, `i18n_full.js`, `atlas_loader.css`, `atlas_loader.js`, `galaxy_card.css`, `galaxy_card.js`, `globe_vasturiano.js`, `countries_lite.geojson`). Also expose `window.ATLAS_STATIC_VER = "{{ static_ver }}";` in `<head>` so dynamic JS loaders (lazy `i18n_full.js`, `countries_lite.geojson`, lazy `d3.min.js`) use the exact same deploy version.
  - Because `update_atlas.sh` restarts Gunicorn on every deploy, `static_ver` rotates automatically on every release — eliminating stale-cache risk while allowing 1-year browser caching between deploys.

### Pillar 2: Split Globe API (`?lite=1`, `?meta_only=1`, and `/api/globe/country/{iso3}`) + HTTP Cache Headers
- **Backend (`apps/api/services/v2_engines.py` & `apps/api/routers_macro.py`)**:
  - Keep `get_globe_risk_dataset()` in-memory 15-minute cache (`_GLOBE_CACHE`), and derive two zero-overhead cached projections whenever `_GLOBE_CACHE` builds/refreshes:
    1. `_GLOBE_CACHE_BY_ISO: Dict[str, Dict[str, Any]]` — O(1) lookup of any country's full record by uppercase `iso3`.
    2. `_GLOBE_CACHE_LITE: Dict[str, Any]` — compact 222-country dataset containing:
       - Top-level: `total_countries`, `tier_counts`, `chronic_validation`, `mlops_status`.
       - `hotspots`: compact list (`[{iso3, lat, lng, threat_color, effective_realtime_risk_pct}]`, top 25 — no duplicated full dossiers).
       - `countries`: all 222 records trimmed strictly to the summary fields needed for the 3D globe canvas, hover tooltip, country search dropdown, top-8 list, and overview/analytics summary cards:
         `iso3, iso2, name, region, lat, lng, global_rank, effective_realtime_risk_pct, risk_tier, threat_band, threat_color, status_badge_en, status_badge_ar, hidden_stress_flag, current_year, forecast_year, forecast_year_2, current_gdp_pct, predicted_gdp_pct, predicted_gdp_range, predicted_gdp_2028_pct, current_cpi_pct, predicted_cpi_pct, predicted_cpi_range, predicted_cpi_2028_pct, cum_5y_inflation_pct, price_5y_multiplier`.
    3. `_GLOBE_CACHE_META: Dict[str, Any]` — `{total_countries, tier_counts, chronic_validation, mlops_status}` (<1 KB).
  - Update `GET /api/globe/risk-data` in `apps/api/routers_macro.py`:
    - Accept optional query parameters `lite: bool = False` and `meta_only: bool = False`.
    - When neither flag is set: returns the **exact** existing full `_GLOBE_CACHE` (100% backward-compatible).
    - When `meta_only=True`: returns `_GLOBE_CACHE_META`.
    - When `lite=True`: returns `_GLOBE_CACHE_LITE` (target wire size: ~25–45 KB gzip vs. 680 KB gzip).
  - Add `GET /api/globe/country/{country_iso3}` (guarded by `require_feature("FR-15")`):
    - Performs O(1) lookup in `_GLOBE_CACHE_BY_ISO` (refreshing cache if empty/expired) and returns the single country's full record (~2–4 KB gzip). Raises `HttpError(404, ...)` if unknown ISO3.
  - Set `Cache-Control: public, max-age=300, stale-while-revalidate=600` on HTTP responses for `/api/globe/risk-data`, `/api/globe/country/{country_iso3}`, and `/api/globe/history-2000-2026` (all public read-only macro data already cached 15 minutes server-side).
- **Frontend Consumers**:
  - `globe.html`:
    - On boot, requests `/globe/risk-data?lite=1` AND `/globe/country/{focusIso}` (plus `countries_lite.geojson`) in parallel via `Promise.all`.
    - Maintains an in-memory `detailCache = {}` keyed by ISO3.
    - When `selectCountry(iso, fly)` runs: immediately renders KPIs/badge/GDP/CPI from `?lite=1` summary (0 ms visual feedback); if `detailCache[iso]` exists, renders full story/timeline/drivers/news/corridors immediately; otherwise fetches `/globe/country/{iso}` (~50 ms), stores it in `detailCache[iso]`, and fills Tab 1 extras + Tab 2 Story/Timeline/News (with a stale-request guard so rapidly clicking two countries never paints the older response over the newer selection).
    - Defers `/globe/history-2000-2026` until right after initial globe paint (or triggers immediately if the user touches the year slider or passes `?year=` in the URL).
  - `overview.html`:
    - Replaces `/globe/risk-data` (680 KB gzip) with `/globe/country/${iso}` (~3 KB gzip), falling back gracefully to `{}`.
  - `analytics.html`:
    - Replaces `/globe/risk-data` on boot with `/globe/risk-data?lite=1` (~35 KB gzip) to populate the 222-country selector and baseline KPIs.
    - Inside `loadCountry()`, fetches `/globe/country/${this.iso}` (with client-side `detailCache[this.iso]`) in parallel with existing country requests, merging it into `grec` so `story_2000_2026_*`, `facing_today_*`, `what_to_do_*`, and `top_drivers` populate identically with ~640 KB less transfer.
  - `trust.html`:
    - Replaces `/globe/risk-data` (680 KB gzip) with `/globe/risk-data?meta_only=1` (<1 KB gzip) since it only reads `mlops_status`.

### Pillar 3: WebP Globe Textures, Simplified GeoJSON Polygons & Dropping Eager `d3.min.js`
- **WebP Globe Textures (`apps/web/static/web/img/globe/`)**:
  - Using local Pillow (`PIL`, WebP verified supported), generate WebP equivalents of all 5 textures (`earth-night.webp`, `earth-blue-marble.webp`, `earth-dark.webp`, `earth-topology.webp`, `night-sky.webp`) at `quality=82, method=6`, capping maximum width at `2048px` (visually sharp on 1080p/4K screens, avoids wasted texture upload memory on mobile GPUs).
  - Target total initial boot texture size (`earth-night.webp` + `earth-topology.webp` + `night-sky.webp`): **~250–400 KB** (down from **1.95 MB**, ~80% reduction).
  - Keep original `.jpg`/`.png` files untouched on disk (0 network cost since nothing requests them unless explicitly accessed, safe fallback if ever referenced).
  - Point `globe_vasturiano.js` `TEXTURES`, `bumpImageUrl`, and `backgroundImageUrl` to the `.webp` files.
- **Simplified GeoJSON (`apps/web/static/web/data/countries_lite.geojson`)**:
  - Generate `countries_lite.geojson` from `countries.geojson` via a deterministic Python simplification script (Ramer-Douglas-Peucker simplification with tolerance tuned around ~0.08–0.10 deg, keeping valid closed rings with >=4 points, rounding coordinates to 2 decimal places, and stripping unused property keys while preserving every ISO resolution key used by `resolveIso3`: `ISO_A3, ISO_A3_EH, ADM0_A3, WB_A3, BRK_A3, SOV_A3, ADMIN`).
  - Keep original `countries.geojson` intact for `globe3d.js` / archival safety.
  - Verification invariant: `countries_lite.geojson` MUST preserve **100% of the exact same non-Antarctica country ISO3 set** as `countries.geojson` (zero dropped small islands or territories) while shrinking raw size from **819 KB → ~180–260 KB raw (~55–80 KB gzip)**.
- **Remove Eager `d3.min.js` on `/globe/`**:
  - Remove `<script src="{% static 'web/vendor/d3.min.js' %}"></script>` from `globe.html` (saves **273 KB raw / 90 KB gzip** on every visit).
  - In `globe_vasturiano.js`: compute `f._lat` / `f._lng` directly from `this.riskMap[iso].lat/lng` when non-zero, falling back to a lightweight pure-JS bounding-box midpoint over the polygon's largest exterior ring (~15 lines, zero D3).
  - In `_mountD3Fallback()` (only executed on browsers without WebGL), dynamically inject `d3.min.js` via a Promise-based `<script>` loader before rendering the SVG fallback.
- **Parallel Boot & GPU Polish (`globe.html`, `globe_vasturiano.js`)**:
  - Add `<link rel="preload" as="image" href="{% static 'web/img/globe/earth-night.webp' %}">` and `<link rel="preload" as="fetch" crossorigin href="{% static 'web/data/countries_lite.geojson' %}?v={{ static_ver }}">` in `globe.html`'s `extra_head`.
  - Allow `globe.init(dataset, preloadedGeoJson)` to accept the already-fetched GeoJSON object from `Promise.all` (falling back to fetching `countries_lite.geojson` if called standalone).
  - Guard `onPolygonHover` so moving the mouse within the same polygon does not re-trigger `polygonAltitude`/`polygonCapColor` updates, and cap WebGL pixel ratio at `Math.min(window.devicePixelRatio || 1, 2)` via `world.renderer().setPixelRatio(...)` to prevent 3x mobile Retina screens from stalling GPU fill rate.

### Pillar 4: Monochrome Spinning Circle Loader on `/globe/` (Keep 395-Triangle Loader Everywhere Else)
- **Full Website (`atlas_loader.js`, `base_app.html`, `landing.html`)**:
  - Preserve the existing 395-triangle boot animation for initial website boot/reload and >2s slow navigations across all non-globe pages.
  - In `base_app.html`: wrap `atlas_loader.css`, `{% include "web/_atlas_loader.html" %}`, and `atlas_loader.js` inside `{% if active_page != 'globe' %} ... {% endif %}` so `/globe/` does not parse 165 KB of triangle CSS or insert 395 unused triangle DOM elements.
  - Also remove `isGlobePage` from the forced `FULL_CYCLE_MIN_MS` branch in `atlas_loader.js` (so even if a user clicks the sidebar link to `/globe/` from another page, `atlas_loader.js` behaves consistently and never locks `/globe/` for 3.4s).
- **3D Globe Viewport Spinner (`globe.html`)**:
  - Render a clean, centered overlay (`#globe-spinner-overlay`) inside `.globe-viewport` visible immediately on HTML paint:
    - Deep obsidian backdrop (`#020611`) matching `.globe-viewport`.
    - Crisp monochrome spinning circle (pure CSS `border` ring with subtle silver track + bright alabaster/chrome animated arc, ~44px diameter, smooth `0.85s` linear spin, zero emojis).
    - Subtle caption below (`Loading 3D World Globe...` / Arabic `جاري تحميل الكرة الأرضية ثلاثية الأبعاد...` when `localStorage.getItem('atlas_lang') === 'ar'`).
  - The instant `this.globe.init(...)` finishes mounting the WebGL globe and polygons, add `.is-hidden` to `#globe-spinner-overlay` (smooth `0.22s` opacity fade, `pointer-events: none`, then `display: none`) — **0 ms forced delay**.
  - Include a safety failsafe (e.g., 10s) and `finally` block so the spinner can never get stuck on network/WebGL error.

### Pillar 5: Site-Wide Conditional Asset Loading (`base_app.html`, `core.js`)
- **`chart.umd.min.js` (201 KB raw / 68 KB gzip)**:
  - Load in `base_app.html` ONLY when `active_page == 'overview' or active_page == 'analytics' or active_page == 'indexes' or active_page == 'admin'` (the exact 4 workspace templates using `Chart`).
- **`galaxy_card.css` & `galaxy_card.js` (16.6 KB raw)**:
  - Load in `base_app.html` ONLY when `active_page == 'overview' or active_page == 'admin' or active_page == 'wallet_inflation' or active_page == 'wallet_seasonal' or active_page == 'wallet_telegram'` (the exact 5 templates using `.atlas-3d-stage` / `.atlas-3d-card`).
- **Lazy-Loaded `i18n_full.js` (72.7 KB raw / 23.3 KB gzip)**:
  - Remove the unconditional synchronous `<script src="...i18n_full.js">` from `base_app.html` and `landing.html`.
  - Add `ATLAS_CORE.ensureI18n()` in `core.js`:
    - If `window.ATLAS_I18N_ENGINE` is already loaded, resolves immediately.
    - Otherwise injects `<script src="/static/web/js/i18n_full.js?v=${window.ATLAS_STATIC_VER || '1'}">` once and caches the Promise.
  - Update `ATLAS_CORE.applyLang(lang)` and `bootShared()` so:
    - When `lang === "en"` (default): `i18n_full.js` is **never downloaded** unless the user clicks `العربية` (saving 72.7 KB raw / 23.3 KB gzip on every English page load).
    - When `lang === "ar"` (either saved in `localStorage` on boot or toggled via button): `applyLang("ar")` sets `dir="rtl"` / button label immediately, awaits `ensureI18n()`, then starts the observer and translates the DOM (`translateDOM("ar")`), and dispatches `atlas:lang` cleanly so page scripts re-render with `ATLAS_I18N_ENGINE` ready.
  - Check `country_brief.html` (standalone printable template): keep its inline `i18n_full.js` script or wire the same `ensureI18n()` helper — builder call to ensure Arabic print briefs never regress.

### Pillar 6: Verification & Performance Benchmarks
- **Automated Tests**:
  - All existing tests pass (`apps.platform_core.tests`, `apps.platform_core.tests_autonomous`, `apps.realtime.tests`, `apps.warehouse.tests`), `python manage.py check` (0 issues), and `ZERO_EMOJI_OK`.
  - Add dedicated tests covering:
    1. `GET /api/globe/risk-data?lite=1` returns all 222 countries, required summary keys, omits heavy prose (`story_2000_2026_en`, `timeline_2000_2026`, `recent_news`), is >80% smaller than full JSON, and sets `Cache-Control`.
    2. `GET /api/globe/risk-data?meta_only=1` returns `mlops_status` without `countries` array.
    3. `GET /api/globe/country/EGY` returns full country dossier including story, timeline, drivers, and `Cache-Control`; unknown ISO returns 404.
    4. Full `GET /api/globe/risk-data` remains 100% backward-compatible.
    5. `countries_lite.geojson` exists, parses cleanly, preserves 100% of non-Antarctica country ISO3 codes from `countries.geojson`, and is significantly smaller.
    6. All 5 `.webp` globe textures exist and are valid WebP images significantly smaller than originals.
    7. `base_app.html` conditional loading (e.g., `/globe/` omits `chart.umd.min.js`, `atlas_loader.css`, `d3.min.js`, and includes `#globe-spinner-overlay`; `/analytics/` includes `chart.umd.min.js`).
    8. `settings.WHITENOISE_MAX_AGE` is configured for long-term production caching (`>= 86400` when `not DEBUG`).
- **Live Deployment & Before/After Benchmark (`https://atlasecon.tech`) *(Builder/Agent Call — Confirm on Approval)***:
  - Deployment to live production (`https://atlasecon.tech` via `git push origin main` -> `.github/workflows/deploy-azure-vm.yml` -> Azure VM) **is included in scope** after all local tests pass.
  - Capture a fresh pre-deploy live baseline against `https://atlasecon.tech` (wire bytes, latency, and `Cache-Control` headers on `/static/web/vendor/globe.gl.min.js`, `/api/globe/risk-data`, and `/static/web/data/countries.geojson`) *before* pushing.
  - Stage files selectively by path (never `git add -A` or `scripts/push_and_deploy.ps1`) so the untracked `ATLAS_MIU_Technical_Document.pdf` stays untouched and uncommitted.
  - Secondary Hugging Face Space deployment (`scripts/deploy_hf_space.py`) is **out of scope** (Azure VM is production).
  - After Azure VM rollout completes, run `scripts/smoke_check_live.py --url https://atlasecon.tech` and capture post-deploy live headers, wire bytes, and timings (`/static/web/vendor/globe.gl.min.js`, `/static/web/img/globe/earth-night.webp`, `/static/web/data/countries_lite.geojson`, `/api/globe/risk-data?lite=1`, `/api/globe/country/EGY`) to confirm the before-vs-after speedup.

---

## 6. What's Left to the Builder

- Exact Ramer-Douglas-Peucker simplification tolerance (tune between `0.06` and `0.12` degrees so country shapes look sharp at normal globe zoom while hitting <=260 KB raw and preserving every non-Antarctica ISO3).
- Exact WebP quality/resize parameters (e.g., `quality=80–85`, max width `2048px`) based on visual sharpness check on all 5 textures.
- Exact visual styling details of `.globe-spinner-overlay` (keeping strictly monochrome Obsidian/Chrome DNA, zero emojis).
- Whether `country_brief.html` uses `?v={{ static_ver }}` with synchronous or lazy `i18n_full.js` (whichever guarantees printable Arabic reports work cleanly without extra risk).
- Exact implementation of `ATLAS_STATIC_VERSION` fallback chain in `atlas/settings.py` (git short SHA -> env var -> fallback mtime hash).
