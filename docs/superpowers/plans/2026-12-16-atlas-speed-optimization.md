# ATLAS Site-Wide & 3D Globe Speed Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut `/globe/` cold load from ~5–7s to ~1.2–1.8s (and repeat loads to <0.5s) and make site-wide navigation near-instant without changing visual design, framework, or existing API/test contracts.

**Architecture:** Keep Django templates + WhiteNoise `CompressedStaticFilesStorage`, add 1-year production static caching paired with an automatic deploy-scoped `?v={{ static_ver }}` token, split `/api/globe/risk-data` into `?lite=1` (~35 KB gzip) / `?meta_only=1` (<1 KB) plus O(1) `/api/globe/country/{iso3}` (~3 KB), optimize globe textures to WebP and borders to `countries_lite.geojson` while removing eager `d3.min.js`, replace `/globe/`'s forced 3.4s triangle lock with an instant monochrome spinning circle, and conditionally load `chart.umd.min.js`, `galaxy_card.*`, and lazy `i18n_full.js`.

**Tech Stack:** Django 5, Django Ninja, WhiteNoise, Pillow (WebP), Python 3.12 (`D:\graduation\Atlas\.venv\Scripts\python.exe`), vanilla JS/CSS, GitHub Actions Azure VM deploy.

**Spec:** [2026-12-16-atlas-speed-optimization-design.md](file:///D:/graduation/Atlas/docs/superpowers/specs/2026-12-16-atlas-speed-optimization-design.md)

## Global Constraints

- Zero emojis anywhere in templates, JS, CSS, or Python (`ZERO_EMOJI_OK` enforced).
- Zero database migrations and zero new runtime pip/npm dependencies (Pillow with WebP is already installed in `.venv`).
- Keep `whitenoise.storage.CompressedStaticFilesStorage` (do NOT switch to `CompressedManifestStaticFilesStorage`, which breaks `manage.py test` without `staticfiles/` manifest).
- `GET /api/globe/risk-data` with no query params must stay 100% backward-compatible with its existing full payload schema.
- Keep original `.jpg`/`.png` globe textures and `countries.geojson` untouched on disk.
- Keep the 395-triangle boot animation intact for the rest of the website (initial boot/reload and >2s slow navs); replace it ONLY on `/globe/` with a monochrome spinning circle that dismisses immediately when the 3D Globe is ready.
- Never stage or commit the untracked `ATLAS_MIU_Technical_Document.pdf`; never run `git add -A` or `scripts/push_and_deploy.ps1`.
- Secondary Hugging Face Space deployment (`scripts/deploy_hf_space.py`) is out of scope; production is Azure VM (`https://atlasecon.tech`) via `git push origin main`.
- Run local commands using PowerShell 5.1 syntax (`;` + `$LASTEXITCODE`, never `&&`/`||`).

## Review Focus

1. **Derived cache staleness after `invalidate_globe_cache()`**: Submitting a live Voices From Inside story calls `invalidate_globe_cache()`; `_GLOBE_CACHE_LITE`, `_GLOBE_CACHE_META`, and `_GLOBE_CACHE_BY_ISO` must all clear alongside `_GLOBE_CACHE` so `?lite=1`, `?meta_only=1`, and `/api/globe/country/{iso3}` never serve stale data. *(Pinned in Task 2)*
2. **Case-insensitive & unknown ISO3 lookup on `/api/globe/country/{country_iso3}`**: Lowercase (`egy`), whitespace-padded, or mixed-case codes must return 200 for valid countries, and unknown ISO3 (`ZZZ`) must return clean HTTP 404 (never 500). *(Pinned in Task 2)*
3. **GeoJSON simplification losing small states or breaking closed rings**: Simplifying `countries.geojson` into `countries_lite.geojson` must preserve 100% of the exact non-Antarctica ISO3 country set (including small island/city states) and guarantee every polygon ring has `>= 4` vertices with `ring[0] == ring[-1]`. *(Pinned in Task 3)*
4. **Rapid country-click race & deferred history on `/globe/`**: Clicking Country A then rapidly clicking Country B before A's `/api/globe/country/A` returns must not allow A's late response to overwrite B's drawer; and deferring `/globe/history-2000-2026` must still load history immediately if `?year=` is in the URL or the user moves the slider before background load finishes. *(Pinned in Task 4)*
5. **Arabic (`ar`) boot & toggle race with lazy `i18n_full.js`**: Visiting a page with saved `atlas_lang=ar` or `?lang=ar`, or clicking `العربية`, must load `i18n_full.js` before translating the DOM (`ATLAS_I18N_ENGINE.translateDOM("ar")`), while English visits must never emit a synchronous `<script src="...i18n_full.js">` tag. *(Pinned in Task 5)*

---

## File Structure

- `atlas/settings.py`: Production `WHITENOISE_MAX_AGE` (`31536000` when `not DEBUG`, else `0`) and boot-computed `ATLAS_STATIC_VERSION`.
- `apps/web/views.py`: Expose `static_ver` in `_base_context()` and `country_brief_view()`.
- `apps/api/services/v2_engines.py`: Derived caches (`_GLOBE_CACHE_LITE`, `_GLOBE_CACHE_META`, `_GLOBE_CACHE_BY_ISO`), `get_globe_risk_dataset_lite()`, `get_globe_risk_meta()`, `get_globe_country_detail(iso3)`, and unified `invalidate_globe_cache()`.
- `apps/api/routers_macro.py`: Extend `GET /globe/risk-data` (`lite`, `meta_only`), add `GET /globe/country/{country_iso3}`, attach `Cache-Control: public, max-age=300, stale-while-revalidate=600` on read-only globe endpoints.
- `scripts/optimize_globe_assets.py` + generated static assets (`apps/web/static/web/img/globe/*.webp`, `apps/web/static/web/data/countries_lite.geojson`): Reproducible WebP texture and RDP-simplified GeoJSON generator.
- `apps/web/static/web/js/globe_vasturiano.js` + `apps/web/templates/web/globe.html` + `apps/web/static/web/js/atlas_loader.js`: Parallel `/globe/` boot, `.webp` textures, `countries_lite.geojson`, pure-JS centroids + lazy `d3.min.js` fallback, hover/DPR GPU optimization, stale-click guarded country detail fetch, deferred history fetch, and monochrome spinning circle overlay replacing the 395-triangle lock on `/globe/`.
- `apps/web/templates/web/base_app.html` + `apps/web/static/web/js/core.js` + `apps/web/templates/web/landing.html` + `apps/web/templates/web/country_brief.html`: Unified `?v={{ static_ver }}`, conditional `chart.umd.min.js`, `galaxy_card.*`, and `atlas_loader.*` (omitted on `/globe/`), plus lazy `ATLAS_CORE.ensureI18n()`.
- `apps/web/templates/web/overview.html`, `apps/web/templates/web/analytics.html`, `apps/web/templates/web/trust.html`: Switch from 680 KB `/globe/risk-data` to `/globe/country/{iso}`, `?lite=1` + `/globe/country/{iso}`, and `?meta_only=1`.
- `apps/platform_core/tests_speed.py`: Dedicated regression test suite covering Pillars 1–5 and all 5 Review Focus items.

---

### Task 1: Long-Term Static Caching & Automatic `ATLAS_STATIC_VERSION` Cache-Busting

**Files:**
- Modify: `atlas/settings.py:113-122`
- Modify: `apps/web/views.py:25-35`, `apps/web/views.py:209-231`
- Modify: `apps/web/templates/web/base_app.html:12-22`, `apps/web/templates/web/base_app.html:317-324`
- Modify: `apps/web/templates/web/landing.html:11-16`, `apps/web/templates/web/landing.html:358-362`, `apps/web/templates/web/landing.html:860-865`
- Modify: `apps/web/templates/web/country_brief.html:8-10`, `apps/web/templates/web/country_brief.html:230-256`
- Create: `apps/platform_core/tests_speed.py`

**Interfaces:**
- Consumes: Django `settings.DEBUG`, `BASE_DIR`, `apps/web/views.py::_base_context`.
- Produces:
  - `settings.WHITENOISE_MAX_AGE: int` (`31536000` when `not DEBUG`, `0` when `DEBUG`)
  - `settings.ATLAS_STATIC_VERSION: str` (non-empty 8–12 char alphanumeric token computed once at startup)
  - Template context variable `static_ver: str` in `_base_context()` and `country_brief_view()`
  - Global JS variable `window.ATLAS_STATIC_VER` set in `<head>` of `base_app.html` and `landing.html`

- [ ] **Step 1: Write failing caching & version-token tests in `apps/platform_core/tests_speed.py`**

Create `apps/platform_core/tests_speed.py` with `StaticCachingTests(TestCase)`:
- `test_whitenoise_max_age_and_static_version_configured`:
  - Assert `hasattr(settings, "ATLAS_STATIC_VERSION")` and `len(settings.ATLAS_STATIC_VERSION) >= 6` and alphanumeric.
  - Assert `settings.STORAGES["staticfiles"]["BACKEND"] == "whitenoise.storage.CompressedStaticFilesStorage"`.
  - Import helper `compute_whitenoise_max_age(debug: bool) -> int` from `atlas.settings` and assert `compute_whitenoise_max_age(False) == 31536000` and `compute_whitenoise_max_age(True) == 0`.
- `test_landing_and_base_templates_emit_static_ver`:
  - `GET /` returns 200; response body contains `f"studio.css?v={settings.ATLAS_STATIC_VERSION}"`, `f"core.js?v={settings.ATLAS_STATIC_VERSION}"`, and `f'window.ATLAS_STATIC_VER = "{settings.ATLAS_STATIC_VERSION}"'`.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.StaticCachingTests -v 2`
Expected: FAIL (`ATLAS_STATIC_VERSION` / `compute_whitenoise_max_age` not defined).

- [ ] **Step 3: Implement `compute_whitenoise_max_age`, `WHITENOISE_MAX_AGE`, and `ATLAS_STATIC_VERSION` in `atlas/settings.py` and wire `static_ver`**

In `atlas/settings.py` (around line 113):
- Add `compute_whitenoise_max_age(debug: bool) -> int` returning `0 if debug else 31536000` and set `WHITENOISE_MAX_AGE = compute_whitenoise_max_age(DEBUG)`.
- Add `_resolve_static_version(base_dir: Path) -> str` trying: (1) `os.getenv("ATLAS_STATIC_VERSION")`, (2) `subprocess.check_output(["git", "rev-parse", "--short=8", "HEAD"], cwd=base_dir, timeout=2)` stripped, (3) deterministic hex hash of `studio.css` + `core.js` mtime/size (never raises even without `.git`). Set `ATLAS_STATIC_VERSION = _resolve_static_version(BASE_DIR)`.
- In `apps/web/views.py`: add `"static_ver": getattr(dj_settings, "ATLAS_STATIC_VERSION", "1")` to `_base_context()` and to `country_brief_view()`'s render dict.
- In `base_app.html`, `landing.html`, and `country_brief.html`: replace manual `?v=N` on ATLAS-authored CSS/JS (`studio.css`, `galaxy_card.css/js`, `atlas_loader.css/js`, `core.js`) with `?v={{ static_ver }}`, and set `<script>window.ATLAS_STATIC_VER = "{{ static_ver }}";</script>` alongside `ATLAS_CONFIG` in `<head>`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.StaticCachingTests -v 2`
Expected: PASS (2 tests OK).

- [ ] **Step 5: Commit**

```powershell
cd D:\graduation\Atlas
git add atlas/settings.py apps/web/views.py apps/web/templates/web/base_app.html apps/web/templates/web/landing.html apps/web/templates/web/country_brief.html apps/platform_core/tests_speed.py
git commit -m "perf(static): enable 1-year WhiteNoise caching with deploy-scoped static_ver"
```

---

### Task 2: Split Globe API (`?lite=1`, `?meta_only=1`, `/api/globe/country/{iso3}`) + HTTP Cache Headers

**Files:**
- Modify: `apps/api/services/v2_engines.py:130-135`, `apps/api/services/v2_engines.py:505-512`, `apps/api/services/v2_engines.py:1025-1040`
- Modify: `apps/api/routers_macro.py:19-63`
- Test: `apps/platform_core/tests_speed.py`

**Interfaces:**
- Consumes: `get_globe_risk_dataset(force_refresh: bool = False)` and `invalidate_globe_cache()` in `apps/api/services/v2_engines.py`.
- Produces:
  - `GLOBE_LITE_COUNTRY_FIELDS: Tuple[str, ...]` (the 26 summary keys specified in spec Section 5, Pillar 2)
  - `get_globe_risk_dataset_lite(force_refresh: bool = False) -> Dict[str, Any]`
  - `get_globe_risk_meta(force_refresh: bool = False) -> Dict[str, Any]`
  - `get_globe_country_detail(country_iso3: str) -> Optional[Dict[str, Any]]`
  - `GET /api/globe/risk-data` supporting optional query params `lite: bool = False`, `meta_only: bool = False`
  - `GET /api/globe/country/{country_iso3}` returning single full country dict or HTTP 404
  - HTTP `Cache-Control: public, max-age=300, stale-while-revalidate=600` on `/api/globe/risk-data`, `/api/globe/country/{country_iso3}`, and `/api/globe/history-2000-2026`

- [ ] **Step 1: Write failing API split, cache invalidation, and header tests in `apps/platform_core/tests_speed.py`**

Add `GlobeApiSplitTests(TestCase)` with:
- `test_globe_risk_data_lite_and_meta_only_and_backward_compat`:
  - Call `GET /api/globe/risk-data` (full), `GET /api/globe/risk-data?lite=1`, and `GET /api/globe/risk-data?meta_only=1`.
  - Assert full returns 200 with `story_2000_2026_en` present on countries.
  - Assert `?lite=1` returns 200, same `total_countries` count, every country includes all summary fields (`iso3`, `name`, `effective_realtime_risk_pct`, `threat_color`, `status_badge_en`, `current_gdp_pct`, `predicted_gdp_pct`, `current_cpi_pct`, `predicted_cpi_pct`), omits heavy fields (`story_2000_2026_en`, `inside_story_en`, `timeline_2000_2026`, `recent_news`, `top_drivers`), `hotspots` items contain only `{iso3, lat, lng, threat_color, effective_realtime_risk_pct}`, raw JSON byte size is `< 0.25 * len(full_bytes)`, and `Cache-Control` contains `max-age=300`.
  - Assert `?meta_only=1` returns 200 with `mlops_status`, `total_countries`, `tier_counts`, `chronic_validation`, does NOT contain `"countries"`, raw size `< 4096` bytes, and `Cache-Control` contains `max-age=300`.
- `test_globe_country_detail_endpoint_case_and_404` *(Review Focus #2)*:
  - `GET /api/globe/country/EGY` returns 200 with `iso3 == "EGY"`, `story_2000_2026_en`, `timeline_2000_2026`, `top_drivers`, and `Cache-Control` containing `max-age=300`.
  - `GET /api/globe/country/egy` (lowercase) returns 200 with `iso3 == "EGY"`.
  - `GET /api/globe/country/ZZZ` returns 404.
- `test_globe_history_has_cache_control_header`:
  - `GET /api/globe/history-2000-2026` returns 200 and `Cache-Control` contains `max-age=300`.
- `test_invalidate_globe_cache_clears_all_derived_caches` *(Review Focus #1)*:
  - Populate full, lite, meta, and detail caches; call `invalidate_globe_cache()`; assert `_GLOBE_CACHE`, `_GLOBE_CACHE_LITE`, `_GLOBE_CACHE_META`, and `_GLOBE_CACHE_BY_ISO` are all `None` / empty.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.GlobeApiSplitTests -v 2`
Expected: FAIL (`?lite=1` returns full payload, `/api/globe/country/EGY` returns 404, missing `Cache-Control`).

- [ ] **Step 3: Implement derived caches in `apps/api/services/v2_engines.py` and endpoints/headers in `apps/api/routers_macro.py`**

In `apps/api/services/v2_engines.py`:
- Add module globals `_GLOBE_CACHE_LITE`, `_GLOBE_CACHE_META`, `_GLOBE_CACHE_BY_ISO` alongside `_GLOBE_CACHE`.
- Define `GLOBE_LITE_COUNTRY_FIELDS` with the exact 26 fields from spec Pillar 2.
- Update `invalidate_globe_cache()` to reset `_GLOBE_CACHE = None`, `_GLOBE_CACHE_TS = 0.0`, `_GLOBE_CACHE_LITE = None`, `_GLOBE_CACHE_META = None`, `_GLOBE_CACHE_BY_ISO = {}`.
- When `get_globe_risk_dataset()` populates `_GLOBE_CACHE`, immediately populate `_GLOBE_CACHE_BY_ISO`, `_GLOBE_CACHE_LITE`, and `_GLOBE_CACHE_META` from it.
- Implement `get_globe_risk_dataset_lite(force_refresh: bool = False) -> Dict[str, Any]`, `get_globe_risk_meta(force_refresh: bool = False) -> Dict[str, Any]`, and `get_globe_country_detail(country_iso3: str) -> Optional[Dict[str, Any]]` (normalizes `.strip().upper()`).

In `apps/api/routers_macro.py`:
- Import `get_globe_risk_dataset_lite`, `get_globe_risk_meta`, `get_globe_country_detail` and `HttpResponse` (already imported) / Django Ninja `response: HttpResponse` parameter to set `response["Cache-Control"] = "public, max-age=300, stale-while-revalidate=600"`.
- Update `get_globe_data(request, response: HttpResponse, lite: bool = False, meta_only: bool = False)`.
- Add `@macro_router.get("/globe/country/{country_iso3}")` calling `require_feature("FR-15")` and `get_globe_country_detail(country_iso3)`; raise `HttpError(404, f"Country '{country_iso3}' not found")` when `None`.
- Add `response: HttpResponse` and the same `Cache-Control` header to `get_globe_history`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.GlobeApiSplitTests apps.platform_core.tests -v 2`
Expected: PASS (all new + existing platform_core tests OK).

- [ ] **Step 5: Commit**

```powershell
cd D:\graduation\Atlas
git add apps/api/services/v2_engines.py apps/api/routers_macro.py apps/platform_core/tests_speed.py
git commit -m "perf(api): add lite/meta globe modes, country detail endpoint, and Cache-Control"
```

---

### Task 3: WebP Globe Textures & Simplified `countries_lite.geojson`

**Files:**
- Create: `scripts/optimize_globe_assets.py`
- Create: `apps/web/static/web/img/globe/earth-night.webp`
- Create: `apps/web/static/web/img/globe/earth-blue-marble.webp`
- Create: `apps/web/static/web/img/globe/earth-dark.webp`
- Create: `apps/web/static/web/img/globe/earth-topology.webp`
- Create: `apps/web/static/web/img/globe/night-sky.webp`
- Create: `apps/web/static/web/data/countries_lite.geojson`
- Test: `apps/platform_core/tests_speed.py`

**Interfaces:**
- Consumes: Existing textures in `apps/web/static/web/img/globe/*.{jpg,png}` and `apps/web/static/web/data/countries.geojson`.
- Produces:
  - 5 `.webp` files in `apps/web/static/web/img/globe/` (max width `2048px`, `quality=82`, `method=6`)
  - `apps/web/static/web/data/countries_lite.geojson` keeping exact non-Antarctica ISO3 set and `ISO_A3, ISO_A3_EH, ADM0_A3, WB_A3, BRK_A3, SOV_A3, ADMIN` properties

- [ ] **Step 1: Write failing asset integrity & size tests in `apps/platform_core/tests_speed.py`**

Add `GlobeStaticAssetsTests(TestCase)` with:
- `test_webp_globe_textures_exist_valid_and_compact`:
  - Assert all 5 `.webp` files exist in `apps/web/static/web/img/globe/`, open cleanly with `PIL.Image.open` (`img.format == "WEBP"` and `img.width <= 2048`).
  - Assert originals (`earth-night.jpg`, `earth-blue-marble.jpg`, `earth-dark.jpg`, `earth-topology.png`, `night-sky.png`) still exist untouched.
  - Assert boot WebP triplet (`earth-night.webp` + `earth-topology.webp` + `night-sky.webp`) total bytes `< 600_000` (vs ~1,950,000 original).
- `test_countries_lite_geojson_preserves_all_countries_and_valid_rings` *(Review Focus #3)*:
  - Load `countries.geojson` and `countries_lite.geojson`.
  - Using the same ISO3 resolution priority (`ISO_A3, ISO_A3_EH, ADM0_A3, WB_A3, BRK_A3, SOV_A3`) excluding Antarctica (`ATA`, `ATF`, `ADMIN == "Antarctica"`), assert the set of resolved ISO3 codes in `countries_lite.geojson` equals 100% of the set in `countries.geojson`.
  - Assert every Polygon / MultiPolygon ring in `countries_lite.geojson` has `len(ring) >= 4` and `ring[0] == ring[-1]`.
  - Assert raw file size of `countries_lite.geojson` is `< 300_000` bytes (vs ~819,000 original) and original `countries.geojson` still exists untouched.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.GlobeStaticAssetsTests -v 2`
Expected: FAIL (`.webp` files and `countries_lite.geojson` do not exist yet).

- [ ] **Step 3: Create `scripts/optimize_globe_assets.py` and run it to generate the WebP textures & `countries_lite.geojson`**

In `scripts/optimize_globe_assets.py`:
- Convert each of the 5 textures via Pillow (`LANCZOS` resize only if `width > 2048`, save WebP `quality=82, method=6`, preserving RGB/L cleanly).
- Simplify `countries.geojson` -> `countries_lite.geojson`:
  - Filter out Antarctica (`ATA`, `ATF`, `ADMIN == "Antarctica"`).
  - Run iterative Ramer-Douglas-Peucker (`tolerance=0.09` deg; for tiny rings whose bbox diagonal `< 0.4` deg use `0.02` deg so tiny islands like Singapore/Malta/Bahrain retain clean shapes and `>= 4` closed vertices).
  - Round `[lng, lat]` coordinates to 2 decimal places, deduplicate consecutive identical points, re-close `ring[-1] = ring[0]`, and fall back to original ring (rounded) if simplification collapses a ring below 4 points.
  - Keep only property keys `("ISO_A3", "ISO_A3_EH", "ADM0_A3", "WB_A3", "BRK_A3", "SOV_A3", "ADMIN")`.
  - Dump compact JSON (`separators=(",", ":")`).
- Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe scripts/optimize_globe_assets.py` and confirm printed before/after byte sizes.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.GlobeStaticAssetsTests -v 2`
Expected: PASS (2 tests OK).

- [ ] **Step 5: Commit**

```powershell
cd D:\graduation\Atlas
git add scripts/optimize_globe_assets.py apps/web/static/web/img/globe/earth-night.webp apps/web/static/web/img/globe/earth-blue-marble.webp apps/web/static/web/img/globe/earth-dark.webp apps/web/static/web/img/globe/earth-topology.webp apps/web/static/web/img/globe/night-sky.webp apps/web/static/web/data/countries_lite.geojson apps/platform_core/tests_speed.py
git commit -m "perf(globe): add WebP earth textures and simplified countries_lite.geojson"
```

---

### Task 4: Parallel `/globe/` Boot, Pure-JS Centroids, On-Click Country Detail & Monochrome Spinning Circle Loader

**Files:**
- Modify: `apps/web/static/web/js/globe_vasturiano.js:35-255`
- Modify: `apps/web/templates/web/globe.html:1-30`, `apps/web/templates/web/globe.html:170-200`, `apps/web/templates/web/globe.html:390-793`
- Modify: `apps/web/static/web/js/atlas_loader.js:210-235`
- Test: `apps/platform_core/tests_speed.py`

**Interfaces:**
- Consumes:
  - `GET /api/globe/risk-data?lite=1`, `GET /api/globe/country/{iso3}`, `GET /api/globe/history-2000-2026` (Task 2)
  - `/static/web/img/globe/*.webp` and `/static/web/data/countries_lite.geojson` (Task 3)
  - `window.ATLAS_STATIC_VER` and `{{ static_ver }}` (Task 1)
- Produces:
  - `VasturianoAtlasGlobe.prototype.init(dataset, preloadedGeoJson = null)`
  - `#globe-spinner-overlay` monochrome spinning circle inside `.globe-viewport` (0 ms artificial delay)
  - `G_PAGE.detailCache` + `G_PAGE._detailReqSeq` stale-request guard + `G_PAGE.ensureHistory()` deferred history loader

- [ ] **Step 1: Write failing `/globe/` loader, preload, WebP, and stale-click contract tests in `apps/platform_core/tests_speed.py`**

Add `GlobeFrontendOptimizationTests(TestCase)` with:
- `test_globe_template_uses_lite_api_preloads_spinner_and_drops_eager_d3`:
  - Read `apps/web/templates/web/globe.html`.
  - Assert `earth-night.webp` preload and `countries_lite.geojson` preload are present.
  - Assert `vendor/d3.min.js` is NOT eagerly `<script>`-included.
  - Assert `/globe/risk-data?lite=1` and `/globe/country/` are used; assert stale-click sequence guard `_detailReqSeq` and deferred `ensureHistory` exist *(Review Focus #4)*.
  - Assert `#globe-spinner-overlay` exists and `beginLongLoad(0, { minMs: 3400 })` is removed.
  - Assert zero emojis in `globe.html`, `globe_vasturiano.js`, and `atlas_loader.js`.
- `test_globe_vasturiano_uses_webp_pure_js_centroids_and_gpu_guards`:
  - Read `apps/web/static/web/js/globe_vasturiano.js`.
  - Assert `earth-night.webp`, `earth-blue-marble.webp`, `earth-dark.webp`, `earth-topology.webp`, `night-sky.webp`, `countries_lite.geojson` are referenced (no eager `earth-night.jpg` or `night-sky.png`).
  - Assert `setPixelRatio` cap and lazy `d3.min.js` injection helper exist, and `init(dataset, preloadedGeo)` accepts preloaded GeoJSON.
- `test_atlas_loader_keeps_website_boot_but_excludes_globe_forced_lock`:
  - Read `apps/web/static/web/js/atlas_loader.js`.
  - Assert `FULL_CYCLE_MIN_MS = 3400` and `isWebsiteBoot` still exist for the rest of the website, while `isGlobePage` does NOT force `FULL_CYCLE_MIN_MS` (and suppresses the 395-triangle overlay on `/globe/`).

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.GlobeFrontendOptimizationTests -v 2`
Expected: FAIL (old `globe.html`, `globe_vasturiano.js`, and `atlas_loader.js` still have eager `d3.min.js`, 3400 ms lock, JPG/PNG URLs).

- [ ] **Step 3: Update `globe_vasturiano.js`, `globe.html`, and `atlas_loader.js`**

1. In `apps/web/static/web/js/globe_vasturiano.js`:
   - Switch `TEXTURES`, `bumpImageUrl`, and `backgroundImageUrl` to `.webp`.
   - Add pure-JS `computeRingCentroid(geometry)` (largest exterior ring bounding-box midpoint) used only when `riskMap[iso]` lacks non-zero `lat`/`lng`.
   - Update `async init(dataset, preloadedGeo = null)` to use `preloadedGeo` if supplied (otherwise fetch `/static/web/data/countries_lite.geojson?v=${window.ATLAS_STATIC_VER || '1'}`).
   - Guard `onPolygonHover`: `if (hoverD === self.hoverFeature) return;` before updating altitude/capColor; after `new window.Globe(this.el)`, cap pixel ratio via `const r = world.renderer && world.renderer(); if (r && r.setPixelRatio) r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));`.
   - In `_mountD3Fallback()`: dynamically load `/static/web/vendor/d3.min.js` if `typeof window.d3 === "undefined"` before drawing the SVG fallback.
2. In `apps/web/templates/web/globe.html`:
   - Add `<link rel="preload" as="image" href="{% static 'web/img/globe/earth-night.webp' %}" />` and `<link rel="preload" as="fetch" crossorigin href="{% static 'web/data/countries_lite.geojson' %}?v={{ static_ver }}" />` in `extra_head`.
   - Add monochrome `.globe-spinner-overlay` CSS + `#globe-spinner-overlay` markup inside `.globe-viewport` (obsidian `#020611` backdrop, crisp 44px chrome/alabaster rotating arc ring, zero emojis, bilingual loading caption initialized synchronously from `localStorage.getItem('atlas_lang')`).
   - Remove `<script src="{% static 'web/vendor/d3.min.js' %}"></script>` and version `globe_vasturiano.js?v={{ static_ver }}`.
   - Refactor `G_PAGE.init()`:
     - Remove `ATLAS_LOADER.beginLongLoad(0, { minMs: 3400 })`; add a 10s failsafe + `finally` calling `this.hideSpinner()` (0 ms forced delay!).
     - Resolve `focusParam` BEFORE fetching, then run `Promise.all([ATLAS_CORE.api("/globe/risk-data?lite=1"), fetch("/static/web/data/countries_lite.geojson?v=" + (window.ATLAS_STATIC_VER || "1")).then(r => r.json()), ATLAS_CORE.api("/globe/country/" + focusParam).catch(() => null)])` in parallel.
     - Store `focusDetail` in `this.detailCache[focusParam]`, pass `geoJson` into `await this.globe.init(this.data, geoJson)`, render `selectCountry(focusParam, ...)`, hide `#globe-spinner-overlay` immediately, then kick off `this.ensureHistory()` in the background (or await immediately when `?year=` param is present or user touches slider/play).
     - In `selectCountry(iso, fly)`: paint summary KPIs immediately from `?lite=1`, then hydrate full story/drivers/timeline/news from `this.detailCache[iso]` or fetch `/globe/country/${iso}` guarded by `const reqId = ++this._detailReqSeq` so stale clicks never overwrite the active country.
3. In `apps/web/static/web/js/atlas_loader.js`:
   - When `isGlobePage` is true, mark `atlas_site_booted = "1"`, immediately `hide(true)`, and skip the `FULL_CYCLE_MIN_MS` forced lock (leaving `isWebsiteBoot` and all other pages 100% unchanged).

- [ ] **Step 4: Run test to verify it passes**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.GlobeFrontendOptimizationTests -v 2`
Expected: PASS (3 tests OK).

- [ ] **Step 5: Commit**

```powershell
cd D:\graduation\Atlas
git add apps/web/static/web/js/globe_vasturiano.js apps/web/templates/web/globe.html apps/web/static/web/js/atlas_loader.js apps/platform_core/tests_speed.py
git commit -m "perf(globe): parallel boot, pure-JS centroids, click-loaded stories, and instant spinner"
```

---

### Task 5: Site-Wide Conditional Asset Loading (`base_app.html`, `core.js`, `landing.html`) & Slim API Consumers (`overview`, `analytics`, `trust`)

**Files:**
- Modify: `apps/web/templates/web/base_app.html:12-23`, `apps/web/templates/web/base_app.html:317-325`
- Modify: `apps/web/templates/web/landing.html:860-865`
- Modify: `apps/web/static/web/js/core.js:65-85`, `apps/web/static/web/js/core.js:145-152`, `apps/web/static/web/js/core.js:1035-1055`
- Modify: `apps/web/templates/web/overview.html:210-226`
- Modify: `apps/web/templates/web/analytics.html:328-356`, `apps/web/templates/web/analytics.html:420-440`
- Modify: `apps/web/templates/web/trust.html:80-89`
- Test: `apps/platform_core/tests_speed.py`

**Interfaces:**
- Consumes:
  - `GET /api/globe/risk-data?lite=1`, `GET /api/globe/risk-data?meta_only=1`, `GET /api/globe/country/{iso3}` (Task 2)
  - `window.ATLAS_STATIC_VER` and `{{ static_ver }}` (Task 1)
- Produces:
  - `ATLAS_CORE.ensureI18n() -> Promise<object | null>` in `core.js` (idempotent dynamic loader for `i18n_full.js`)
  - Conditional `<link>` / `<script>` rendering in `base_app.html` based on `active_page`

- [ ] **Step 1: Write failing conditional-loading & slim-consumer tests in `apps/platform_core/tests_speed.py`**

Add `SiteWideAssetLoadingTests(TestCase)` (logging in a test user via `client.force_login` / session so gated routes return 200) with:
- `test_globe_page_omits_unused_chart_galaxy_triangle_loader_and_sync_i18n`:
  - `GET /globe/` returns 200; HTML does NOT contain `chart.umd.min.js`, `galaxy_card.css`, `galaxy_card.js`, `atlas_loader.css`, `atlas_loader.js`, `id="atlas-page-loader"`, or `<script src="/static/web/js/i18n_full.js"`; HTML DOES contain `id="globe-spinner-overlay"`.
- `test_chart_and_galaxy_pages_include_only_what_they_need`:
  - `GET /app/` (Overview) returns 200 and includes `chart.umd.min.js`, `galaxy_card.css`, `galaxy_card.js`, `atlas_loader.css`, and omits synchronous `i18n_full.js`.
  - `GET /analytics/` returns 200, includes `chart.umd.min.js` and `atlas_loader.css`, and omits `galaxy_card.css` and `galaxy_card.js`.
  - `GET /wallet/ask/` returns 200, omits `chart.umd.min.js`, `galaxy_card.css`, `galaxy_card.js`, and synchronous `i18n_full.js`.
- `test_slim_api_consumers_never_fetch_full_globe_blob`:
  - Verify `overview.html` fetches `/globe/country/` (not bare `"/globe/risk-data"`).
  - Verify `analytics.html` fetches `/globe/risk-data?lite=1` and `/globe/country/`.
  - Verify `trust.html` fetches `/globe/risk-data?meta_only=1` (not bare `"/globe/risk-data"`).
- `test_core_js_lazy_loads_i18n_for_arabic_without_sync_tag` *(Review Focus #5)*:
  - Verify `landing.html` and `base_app.html` omit synchronous `i18n_full.js` script tags.
  - Verify `core.js` defines `ensureI18n()` and calls it inside `applyLang()` when `this.lang === "ar"`, setting `dir="rtl"` immediately and running `translateDOM("ar")` + dispatching `atlas:lang` once loaded.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed.SiteWideAssetLoadingTests -v 2`
Expected: FAIL (`base_app.html` still unconditionally loads `chart.umd.min.js`, `galaxy_card.*`, `atlas_loader.*`, `i18n_full.js`, and templates still call bare `/globe/risk-data`).

- [ ] **Step 3: Implement conditional asset blocks in `base_app.html`/`landing.html`, `ensureI18n()` in `core.js`, and slim API calls in `overview.html`, `analytics.html`, `trust.html`**

1. In `apps/web/templates/web/base_app.html`:
   - Load `galaxy_card.css?v={{ static_ver }}` and `galaxy_card.js?v={{ static_ver }}` ONLY when `active_page == 'overview' or active_page == 'admin' or active_page == 'wallet_inflation' or active_page == 'wallet_seasonal' or active_page == 'wallet_telegram'`.
   - Load `atlas_loader.css?v={{ static_ver }}`, `{% include "web/_atlas_loader.html" %}`, and `atlas_loader.js?v={{ static_ver }}` ONLY when `active_page != 'globe'`.
   - Load `chart.umd.min.js` ONLY when `active_page == 'overview' or active_page == 'analytics' or active_page == 'indexes' or active_page == 'admin'`.
   - Remove unconditional `<script src="{% static 'web/js/i18n_full.js' %}"></script>` from `base_app.html` and `landing.html`.
2. In `apps/web/static/web/js/core.js`:
   - Add `ensureI18n()` that resolves `window.ATLAS_I18N_ENGINE` immediately if present, or injects `<script src="/static/web/js/i18n_full.js?v=${window.ATLAS_STATIC_VER || '1'}">` once (caching `this._i18nPromise`).
   - Update `applyLang(lang)`: set `this.lang`, `localStorage`, `documentElement.lang`/`dir`, `#lang-label`, `syncAiButtonsLang`, `loadLiveBar()` immediately; if `this.lang === "ar"` and `!window.ATLAS_I18N_ENGINE`, call `this.ensureI18n().then(...)` to start observer, run `translateDOM("ar")`, and dispatch `atlas:lang` (also dispatching `atlas:lang` immediately when engine is already loaded or when switching back to `"en"`).
3. Update consumers:
   - `overview.html`: replace `ATLAS_CORE.api("/globe/risk-data").catch(() => ({ countries: [] }))` with `ATLAS_CORE.api(\`/globe/country/${iso}\`).catch(() => ({}))` and assign `const grec = globe || {};`.
   - `analytics.html`: change `init()` to `ATLAS_CORE.api("/globe/risk-data?lite=1")`, add `detailCache: {}`, and inside `loadCountry()` include `(this.detailCache[this.iso] ? Promise.resolve(this.detailCache[this.iso]) : ATLAS_CORE.api(\`/globe/country/${this.iso}\`).catch(() => null))` inside `Promise.all`, merging into `grec` (`Object.assign({}, this.globeMap[this.iso] || {}, detail || {})`).
   - `trust.html`: change `ATLAS_CORE.api("/globe/risk-data")` to `ATLAS_CORE.api("/globe/risk-data?meta_only=1")`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd D:\graduation\Atlas; & D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests_speed -v 2`
Expected: PASS (all speed tests OK).

- [ ] **Step 5: Commit**

```powershell
cd D:\graduation\Atlas
git add apps/web/templates/web/base_app.html apps/web/templates/web/landing.html apps/web/static/web/js/core.js apps/web/templates/web/overview.html apps/web/templates/web/analytics.html apps/web/templates/web/trust.html apps/platform_core/tests_speed.py
git commit -m "perf(web): conditional Chart/3D/i18n loading and slim globe API consumers"
```

---

### Task 6: Pre-Deploy Baseline, Full Verification, Live Deploy to `https://atlasecon.tech` & Post-Deploy Benchmark

**Files:**
- Commit (docs only, selective): `docs/superpowers/specs/2026-12-16-atlas-speed-optimization-design.md`, `docs/superpowers/plans/2026-12-16-atlas-speed-optimization.md`
- Verify untouched: `ATLAS_MIU_Technical_Document.pdf`

**Interfaces:**
- Consumes: All commits from Tasks 1–5 and live production `https://atlasecon.tech`.
- Produces: Verified passing full test suite, live deployed release on Azure VM, `smoke_check_live.py` PASS, and measured before-vs-after wire-size / header / latency report.

- [ ] **Step 1: Capture pre-deploy live baseline against `https://atlasecon.tech`**

Run a short read-only Python probe measuring live `Cache-Control`, wire bytes (gzipped), and latency on:
- `https://atlasecon.tech/static/web/vendor/globe.gl.min.js`
- `https://atlasecon.tech/static/web/img/globe/earth-night.jpg`
- `https://atlasecon.tech/static/web/data/countries.geojson`
- `https://atlasecon.tech/api/globe/risk-data`

Record exact baseline numbers before pushing.

- [ ] **Step 2: Run full Django check, zero-emoji check, and complete test suite**

Run:
```powershell
cd D:\graduation\Atlas
& D:\graduation\Atlas\.venv\Scripts\python.exe manage.py check
& D:\graduation\Atlas\.venv\Scripts\python.exe manage.py test apps.platform_core.tests apps.platform_core.tests_autonomous apps.platform_core.tests_speed apps.realtime.tests apps.warehouse.tests -v 2
```
And verify zero emojis across all modified templates/JS/CSS/Python files (`ZERO_EMOJI_OK`).
Expected: `System check identified no issues (0 silenced).`, 100% tests `OK`, `ZERO_EMOJI_OK`.

- [ ] **Step 3: Commit spec + plan selectively (verify `ATLAS_MIU_Technical_Document.pdf` remains untracked) and push to `origin/main`**

```powershell
cd D:\graduation\Atlas
git status --short
git add docs/superpowers/specs/2026-12-16-atlas-speed-optimization-design.md docs/superpowers/plans/2026-12-16-atlas-speed-optimization.md
git commit -m "docs(plan): add ATLAS speed optimization design spec and implementation plan"
git push origin main
```
Expected: Clean push to `origin/main` (if remote moved, `git pull --rebase origin main` then push), `ATLAS_MIU_Technical_Document.pdf` still untracked.

- [ ] **Step 4: Wait for Azure VM rollout, run live smoke sentinel, and capture post-deploy benchmark**

Wait for `.github/workflows/deploy-azure-vm.yml` / `update_atlas.sh` to finish rolling out (verify live `/static/web/img/globe/earth-night.webp` returns HTTP 200 and `/api/globe/risk-data?lite=1` returns compact payload), then run:
```powershell
cd D:\graduation\Atlas
& D:\graduation\Atlas\.venv\Scripts\python.exe scripts/smoke_check_live.py --url https://atlasecon.tech
```
And run the same Python live probe against:
- `https://atlasecon.tech/static/web/vendor/globe.gl.min.js` (expect `Cache-Control` with `max-age=31536000`)
- `https://atlasecon.tech/static/web/img/globe/earth-night.webp` (expect HTTP 200, `max-age=31536000`, ~80% smaller than `.jpg`)
- `https://atlasecon.tech/static/web/data/countries_lite.geojson` (expect HTTP 200, `max-age=31536000`, ~70% smaller than `countries.geojson`)
- `https://atlasecon.tech/api/globe/risk-data?lite=1` (expect HTTP 200, `max-age=300`, ~30–45 KB gzip vs 680 KB!)
- `https://atlasecon.tech/api/globe/risk-data?meta_only=1` (expect HTTP 200, <1 KB gzip)
- `https://atlasecon.tech/api/globe/country/EGY` (expect HTTP 200, ~3 KB gzip, `max-age=300`)

Expected: `smoke_check_live.py` PASS + verified before-vs-after speedup numbers.
