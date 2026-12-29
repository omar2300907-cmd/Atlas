"""
Speed optimization test suite for ATLAS static caching and cache-busting.
"""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, TransactionTestCase


class StaticCachingTests(TestCase):
    def test_whitenoise_max_age_and_static_version_configured(self):
        self.assertTrue(hasattr(settings, "ATLAS_STATIC_VERSION"))
        ver = settings.ATLAS_STATIC_VERSION
        self.assertIsInstance(ver, str)
        self.assertGreaterEqual(len(ver), 6)
        self.assertTrue(ver.isalnum(), f"Expected alphanumeric ATLAS_STATIC_VERSION, got {ver!r}")

        self.assertEqual(
            settings.STORAGES["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedStaticFilesStorage",
        )

        from atlas.settings import _resolve_static_version, compute_whitenoise_max_age

        self.assertEqual(compute_whitenoise_max_age(False), 31536000)
        self.assertEqual(compute_whitenoise_max_age(True), 0)
        self.assertTrue(hasattr(settings, "WHITENOISE_MAX_AGE"))
        self.assertIn(settings.WHITENOISE_MAX_AGE, (0, 31536000))

        # Fallback path without .git or env var must still yield an alphanumeric token
        with patch.dict(os.environ, {"ATLAS_STATIC_VERSION": ""}):
            with tempfile.TemporaryDirectory() as tmp:
                fb = _resolve_static_version(Path(tmp))
                self.assertGreaterEqual(len(fb), 6)
                self.assertTrue(fb.isalnum())

    def test_landing_and_base_templates_emit_static_ver(self):
        ver = settings.ATLAS_STATIC_VERSION
        client = Client()
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode("utf-8")
        self.assertIn(f"studio.css?v={ver}", body)
        self.assertIn(f"core.js?v={ver}", body)
        self.assertIn(f"atlas_loader.css?v={ver}", body)
        self.assertIn(f"atlas_loader.js?v={ver}", body)
        self.assertIn(f'window.ATLAS_STATIC_VER = "{ver}"', body)

        User = get_user_model()
        user = User.objects.create_user(username="speed_tester", password="pw")
        client.force_login(user)

        app_resp = client.get("/app/")
        self.assertEqual(app_resp.status_code, 200)
        app_body = app_resp.content.decode("utf-8")
        self.assertIn(f"studio.css?v={ver}", app_body)
        self.assertIn(f"galaxy_card.css?v={ver}", app_body)
        self.assertIn(f"atlas_loader.css?v={ver}", app_body)
        self.assertIn(f"atlas_loader.js?v={ver}", app_body)
        self.assertNotIn(f"i18n_full.js?v={ver}", app_body)
        self.assertIn(f"core.js?v={ver}", app_body)
        self.assertIn(f"galaxy_card.js?v={ver}", app_body)
        self.assertIn(f'window.ATLAS_STATIC_VER = "{ver}"', app_body)

        brief_resp = client.get("/brief/EGY/")
        self.assertEqual(brief_resp.status_code, 200)
        brief_body = brief_resp.content.decode("utf-8")
        self.assertIn(f"atlas_loader.css?v={ver}", brief_body)
        self.assertIn(f"atlas_loader.js?v={ver}", brief_body)
        self.assertIn(f"i18n_full.js?v={ver}", brief_body)

    def test_pricing_template_emits_static_ver(self):
        import re

        ver = settings.ATLAS_STATIC_VERSION
        resp = Client().get("/pricing/")
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode("utf-8")
        self.assertIn(f"studio.css?v={ver}", body)
        self.assertNotRegex(body, r'studio\.css\?v=9(?=["\'\s>])')
        pricing_tpl = (
            Path(settings.BASE_DIR) / "apps" / "web" / "templates" / "web" / "pricing.html"
        ).read_text(encoding="utf-8")
        self.assertNotIn("?v=9", pricing_tpl)
        self.assertIn("studio.css' %}?v={{ static_ver }}", pricing_tpl)


class GlobeApiSplitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from apps.warehouse.models import Country

        Country.objects.get_or_create(
            iso3="EGY",
            defaults={
                "iso2": "EG",
                "name": "Egypt",
                "region": "Middle East & North Africa",
                "income_group": "Lower middle income",
                "capital": "Cairo",
                "latitude": 30.04,
                "longitude": 31.23,
            },
        )
        Country.objects.get_or_create(
            iso3="VEN",
            defaults={
                "iso2": "VE",
                "name": "Venezuela, RB",
                "region": "Latin America & Caribbean",
                "income_group": "Upper middle income",
                "capital": "Caracas",
                "latitude": 10.48,
                "longitude": -66.90,
            },
        )

    def setUp(self):
        from apps.api.services.v2_engines import invalidate_globe_cache

        invalidate_globe_cache()

    def tearDown(self):
        from apps.api.services.v2_engines import invalidate_globe_cache

        invalidate_globe_cache()

    def test_globe_risk_data_lite_and_meta_only_and_backward_compat(self):
        from apps.api.services.v2_engines import GLOBE_LITE_COUNTRY_FIELDS

        client = Client()

        full_resp = client.get("/api/globe/risk-data")
        self.assertEqual(full_resp.status_code, 200)
        self.assertIn("max-age=300", full_resp.headers.get("Cache-Control", ""))
        self.assertIn("stale-while-revalidate=600", full_resp.headers.get("Cache-Control", ""))
        full_data = full_resp.json()
        self.assertGreater(full_data["total_countries"], 150)
        self.assertIn("story_2000_2026_en", full_data["countries"][0])

        lite_resp = client.get("/api/globe/risk-data?lite=1")
        self.assertEqual(lite_resp.status_code, 200)
        self.assertIn("max-age=300", lite_resp.headers.get("Cache-Control", ""))
        self.assertIn("stale-while-revalidate=600", lite_resp.headers.get("Cache-Control", ""))
        lite_data = lite_resp.json()
        self.assertEqual(lite_data["total_countries"], full_data["total_countries"])
        self.assertEqual(len(lite_data["countries"]), len(full_data["countries"]))

        required_summary_keys = (
            "iso3",
            "name",
            "effective_realtime_risk_pct",
            "threat_color",
            "status_badge_en",
            "current_gdp_pct",
            "predicted_gdp_pct",
            "current_cpi_pct",
            "predicted_cpi_pct",
        )
        omitted_heavy_keys = (
            "story_2000_2026_en",
            "inside_story_en",
            "timeline_2000_2026",
            "recent_news",
            "top_drivers",
        )
        for rec in lite_data["countries"]:
            self.assertEqual(set(rec.keys()), set(GLOBE_LITE_COUNTRY_FIELDS))
            for k in required_summary_keys:
                self.assertIn(k, rec)
            for k in omitted_heavy_keys:
                self.assertNotIn(k, rec)

        self.assertGreater(len(lite_data["hotspots"]), 0)
        expected_hotspot_keys = {"iso3", "lat", "lng", "threat_color", "effective_realtime_risk_pct"}
        for hs in lite_data["hotspots"]:
            self.assertEqual(set(hs.keys()), expected_hotspot_keys)

        self.assertLess(len(lite_resp.content), 0.25 * len(full_resp.content))

        meta_resp = client.get("/api/globe/risk-data?meta_only=1")
        self.assertEqual(meta_resp.status_code, 200)
        self.assertIn("max-age=300", meta_resp.headers.get("Cache-Control", ""))
        self.assertIn("stale-while-revalidate=600", meta_resp.headers.get("Cache-Control", ""))
        meta_data = meta_resp.json()
        for k in ("mlops_status", "total_countries", "tier_counts", "chronic_validation"):
            self.assertIn(k, meta_data)
        self.assertNotIn("countries", meta_data)
        self.assertLess(len(meta_resp.content), 4096)

    def test_globe_country_detail_endpoint_case_and_404(self):
        from apps.api.services.v2_engines import get_globe_country_detail

        client = Client()
        resp = client.get("/api/globe/country/EGY")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("max-age=300", resp.headers.get("Cache-Control", ""))
        self.assertIn("stale-while-revalidate=600", resp.headers.get("Cache-Control", ""))
        egy = resp.json()
        self.assertEqual(egy["iso3"], "EGY")
        self.assertIn("story_2000_2026_en", egy)
        self.assertIn("timeline_2000_2026", egy)
        self.assertIn("top_drivers", egy)

        lower_resp = client.get("/api/globe/country/egy")
        self.assertEqual(lower_resp.status_code, 200)
        self.assertEqual(lower_resp.json()["iso3"], "EGY")

        padded = get_globe_country_detail(" egy ")
        self.assertIsNotNone(padded)
        self.assertEqual(padded["iso3"], "EGY")

        missing_resp = client.get("/api/globe/country/ZZZ")
        self.assertEqual(missing_resp.status_code, 404)
        self.assertNotIn("max-age=300", missing_resp.headers.get("Cache-Control", ""))

    def test_globe_history_has_cache_control_header(self):
        client = Client()
        resp = client.get("/api/globe/history-2000-2026")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("max-age=300", resp.headers.get("Cache-Control", ""))
        self.assertIn("stale-while-revalidate=600", resp.headers.get("Cache-Control", ""))

    def test_invalidate_globe_cache_clears_all_derived_caches(self):
        from apps.api.services import v2_engines

        full = v2_engines.get_globe_risk_dataset()
        lite = v2_engines.get_globe_risk_dataset_lite()
        meta = v2_engines.get_globe_risk_meta()
        egy = v2_engines.get_globe_country_detail("EGY")

        self.assertIsNotNone(full)
        self.assertIsNotNone(lite)
        self.assertIsNotNone(meta)
        self.assertIsNotNone(egy)
        self.assertIsNotNone(v2_engines._GLOBE_CACHE)
        self.assertIsNotNone(v2_engines._GLOBE_CACHE_LITE)
        self.assertIsNotNone(v2_engines._GLOBE_CACHE_META)
        self.assertTrue(bool(v2_engines._GLOBE_CACHE_BY_ISO))

        v2_engines.invalidate_globe_cache()

        self.assertIsNone(v2_engines._GLOBE_CACHE)
        self.assertEqual(v2_engines._GLOBE_CACHE_TS, 0.0)
        self.assertIsNone(v2_engines._GLOBE_CACHE_LITE)
        self.assertIsNone(v2_engines._GLOBE_CACHE_META)
        self.assertEqual(v2_engines._GLOBE_CACHE_BY_ISO, {})

        # Live Voices From Inside submission must invalidate all derived caches too
        v2_engines.get_globe_risk_dataset_lite()
        self.assertIsNotNone(v2_engines._GLOBE_CACHE_LITE)
        v2_engines.submit_citizen_story(
            country_iso3="EGY",
            pain_category="food_prices",
            stress_level=4,
            story="Cooking oil prices climbed this week in local markets.",
            city="Cairo",
            reporter_name="Test Resident",
        )
        self.assertIsNone(v2_engines._GLOBE_CACHE)
        self.assertIsNone(v2_engines._GLOBE_CACHE_LITE)
        self.assertIsNone(v2_engines._GLOBE_CACHE_META)
        self.assertEqual(v2_engines._GLOBE_CACHE_BY_ISO, {})

    def test_force_refresh_and_ttl_expiry_refresh_derived_caches_in_lockstep(self):
        from apps.api.services import v2_engines

        # Seed initial cache and verify generation consistency across force_refresh and TTL expiry
        gen_state = {"val": 1}
        with patch.object(v2_engines, "_load_mlops_status", side_effect=lambda: {"generation": gen_state["val"]}):
            full_g1 = v2_engines.get_globe_risk_dataset()
            lite_g1 = v2_engines.get_globe_risk_dataset_lite()
            meta_g1 = v2_engines.get_globe_risk_meta()
            self.assertEqual(full_g1["mlops_status"], {"generation": 1})
            self.assertEqual(lite_g1["mlops_status"], {"generation": 1})
            self.assertEqual(meta_g1["mlops_status"], {"generation": 1})

            gen_state["val"] = 2
            full_g2 = v2_engines.get_globe_risk_dataset(force_refresh=True)
            lite_g2 = v2_engines.get_globe_risk_dataset_lite()
            meta_g2 = v2_engines.get_globe_risk_meta()
            self.assertEqual(full_g2["mlops_status"], {"generation": 2})
            self.assertEqual(lite_g2["mlops_status"], {"generation": 2})
            self.assertEqual(meta_g2["mlops_status"], {"generation": 2})

            # Simulate TTL expiry: derived caches must refresh in lockstep with full cache
            gen_state["val"] = 3
            with v2_engines._GLOBE_CACHE_LOCK:
                v2_engines._GLOBE_CACHE_TS = 0.0
            full_g3 = v2_engines.get_globe_risk_dataset()
            lite_g3 = v2_engines.get_globe_risk_dataset_lite()
            meta_g3 = v2_engines.get_globe_risk_meta()
            self.assertEqual(full_g3["mlops_status"], {"generation": 3})
            self.assertEqual(lite_g3["mlops_status"], {"generation": 3})
            self.assertEqual(meta_g3["mlops_status"], {"generation": 3})


class GlobeCacheConcurrencyTests(TransactionTestCase):
    def setUp(self):
        from apps.api.services.v2_engines import invalidate_globe_cache
        from apps.warehouse.models import Country

        Country.objects.get_or_create(
            iso3="EGY",
            defaults={
                "iso2": "EG",
                "name": "Egypt",
                "region": "Middle East & North Africa",
                "income_group": "Lower middle income",
                "capital": "Cairo",
                "latitude": 30.04,
                "longitude": 31.23,
            },
        )
        invalidate_globe_cache()

    def tearDown(self):
        from apps.api.services.v2_engines import invalidate_globe_cache

        invalidate_globe_cache()

    def test_concurrent_globe_reads_invalidation_and_force_refresh_have_no_races(self):
        import threading
        from django.db import connections
        from apps.api.services import v2_engines

        errors = []
        detail_results = []
        lite_results = []
        meta_results = []
        results_lock = threading.Lock()
        start_barrier = threading.Barrier(6)

        def reader_worker(worker_id: int):
            try:
                start_barrier.wait(timeout=10)
                for step in range(25):
                    lite = v2_engines.get_globe_risk_dataset_lite()
                    meta = v2_engines.get_globe_risk_meta()
                    egy = v2_engines.get_globe_country_detail("EGY")
                    full = v2_engines.get_globe_risk_dataset() if step % 5 == 0 else None
                    with results_lock:
                        lite_results.append(lite["total_countries"])
                        meta_results.append(("mlops_status" in meta, meta["total_countries"]))
                        detail_results.append(egy["iso3"] if isinstance(egy, dict) else None)
                        if full is not None:
                            self.assertEqual(full["total_countries"], lite["total_countries"])
            except Exception as exc:
                with results_lock:
                    errors.append((f"reader-{worker_id}", repr(exc)))
            finally:
                connections.close_all()

        def invalidator_worker():
            try:
                start_barrier.wait(timeout=10)
                for _ in range(15):
                    v2_engines.invalidate_globe_cache()
            except Exception as exc:
                with results_lock:
                    errors.append(("invalidator", repr(exc)))
            finally:
                connections.close_all()

        def refresher_worker():
            try:
                start_barrier.wait(timeout=10)
                for _ in range(5):
                    ds = v2_engines.get_globe_risk_dataset(force_refresh=True)
                    lite = v2_engines.get_globe_risk_dataset_lite(force_refresh=True)
                    with results_lock:
                        self.assertGreater(ds["total_countries"], 150)
                        self.assertGreater(lite["total_countries"], 150)
            except Exception as exc:
                with results_lock:
                    errors.append(("refresher", repr(exc)))
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=reader_worker, args=(i,)) for i in range(4)
        ] + [
            threading.Thread(target=invalidator_worker),
            threading.Thread(target=refresher_worker),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
            self.assertFalse(t.is_alive(), "Concurrency worker thread timed out")

        self.assertEqual(errors, [], f"Concurrent cache access raised errors: {errors}")
        self.assertEqual(len(detail_results), 100)
        self.assertTrue(all(iso == "EGY" for iso in detail_results), f"Got unexpected detail results: {set(detail_results)}")
        self.assertTrue(all(cnt > 150 for cnt in lite_results))
        self.assertTrue(all(has_mlops and cnt > 150 for has_mlops, cnt in meta_results))


class GlobeStaticAssetsTests(TestCase):
    ISO_PRIORITY = ("ISO_A3", "ISO_A3_EH", "ADM0_A3", "WB_A3", "BRK_A3", "SOV_A3")
    EXPECTED_PROP_KEYS = {"ISO_A3", "ISO_A3_EH", "ADM0_A3", "WB_A3", "BRK_A3", "SOV_A3", "ADMIN"}

    @classmethod
    def _resolve_iso3(cls, feature: dict) -> str:
        props = feature.get("properties") or {}
        for key in cls.ISO_PRIORITY:
            val = props.get(key)
            if val and val != "-99" and len(str(val)) == 3:
                return str(val).upper()
        return ""

    @staticmethod
    def _inspect_webp(path: Path) -> tuple[str, int]:
        try:
            from PIL import Image

            with Image.open(path) as img:
                return str(img.format or ""), int(img.width)
        except ModuleNotFoundError:
            hdr = path.read_bytes()[:32]
            if len(hdr) < 30 or hdr[:4] != b"RIFF" or hdr[8:12] != b"WEBP":
                return "UNKNOWN", 0
            chunk = hdr[12:16]
            if chunk == b"VP8X":
                width = 1 + int.from_bytes(hdr[24:27], "little")
            elif chunk == b"VP8L" and hdr[20] == 0x2F:
                bits = int.from_bytes(hdr[21:25], "little")
                width = (bits & 0x3FFF) + 1
            elif chunk == b"VP8 " and hdr[23:26] == b"\x9d\x01\x2a":
                width = int.from_bytes(hdr[26:28], "little") & 0x3FFF
            else:
                width = 0
            return "WEBP", width

    def test_webp_globe_textures_exist_valid_and_compact(self):
        globe_dir = Path(settings.BASE_DIR) / "apps" / "web" / "static" / "web" / "img" / "globe"
        originals = (
            "earth-night.jpg",
            "earth-blue-marble.jpg",
            "earth-dark.jpg",
            "earth-topology.png",
            "night-sky.png",
        )
        for name in originals:
            orig_path = globe_dir / name
            self.assertTrue(orig_path.is_file(), f"Original texture missing: {orig_path}")
            self.assertGreater(orig_path.stat().st_size, 0)

        webp_names = (
            "earth-night.webp",
            "earth-blue-marble.webp",
            "earth-dark.webp",
            "earth-topology.webp",
            "night-sky.webp",
        )
        for name in webp_names:
            webp_path = globe_dir / name
            self.assertTrue(webp_path.is_file(), f"WebP texture missing: {webp_path}")
            fmt, width = self._inspect_webp(webp_path)
            self.assertEqual(fmt, "WEBP", f"Expected WEBP format for {name}, got {fmt}")
            self.assertGreater(width, 0, f"Expected positive width for {name}")
            self.assertLessEqual(width, 2048, f"Expected width <= 2048 for {name}, got {width}")

        boot_triplet = ("earth-night.webp", "earth-topology.webp", "night-sky.webp")
        boot_bytes = sum((globe_dir / name).stat().st_size for name in boot_triplet)
        self.assertLess(boot_bytes, 600_000, f"Boot WebP triplet too large: {boot_bytes} bytes")

    def test_countries_lite_geojson_preserves_all_countries_and_valid_rings(self):
        import json

        data_dir = Path(settings.BASE_DIR) / "apps" / "web" / "static" / "web" / "data"
        orig_path = data_dir / "countries.geojson"
        lite_path = data_dir / "countries_lite.geojson"

        self.assertTrue(orig_path.is_file(), f"Original countries.geojson missing: {orig_path}")
        self.assertTrue(lite_path.is_file(), f"Simplified countries_lite.geojson missing: {lite_path}")
        self.assertLess(lite_path.stat().st_size, 300_000, f"countries_lite.geojson too large: {lite_path.stat().st_size} bytes")

        orig_data = json.loads(orig_path.read_text(encoding="utf-8"))
        lite_data = json.loads(lite_path.read_text(encoding="utf-8"))

        def non_antarctica_iso3_set(geojson_obj: dict) -> set[str]:
            codes = set()
            for feat in geojson_obj.get("features", []):
                iso = self._resolve_iso3(feat)
                admin = (feat.get("properties") or {}).get("ADMIN", "")
                if iso in ("ATA", "ATF") or admin == "Antarctica":
                    continue
                if iso:
                    codes.add(iso)
            return codes

        orig_isos = non_antarctica_iso3_set(orig_data)
        lite_isos = non_antarctica_iso3_set(lite_data)
        self.assertGreater(len(orig_isos), 150)
        self.assertEqual(lite_isos, orig_isos)

        for feat in lite_data.get("features", []):
            props = feat.get("properties") or {}
            self.assertEqual(set(props.keys()), self.EXPECTED_PROP_KEYS)
            iso = self._resolve_iso3(feat)
            admin = props.get("ADMIN", "")
            self.assertNotIn(iso, ("ATA", "ATF"))
            self.assertNotEqual(admin, "Antarctica")

            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            self.assertIn(gtype, ("Polygon", "MultiPolygon"))
            rings = coords if gtype == "Polygon" else [ring for poly in coords for ring in poly]
            self.assertGreater(len(rings), 0)
            for ring in rings:
                self.assertGreaterEqual(len(ring), 4, f"Ring with < 4 points in {iso}")
                self.assertEqual(ring[0], ring[-1], f"Unclosed ring in {iso}")


class GlobeFrontendOptimizationTests(TestCase):
    EMOJI_RE = None

    @classmethod
    def _emoji_re(cls):
        if cls.EMOJI_RE is None:
            import re

            cls.EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        return cls.EMOJI_RE

    def test_globe_template_uses_lite_api_preloads_spinner_and_drops_eager_d3(self):
        import re

        base = Path(settings.BASE_DIR)
        globe_html_path = base / "apps" / "web" / "templates" / "web" / "globe.html"
        vasturiano_path = base / "apps" / "web" / "static" / "web" / "js" / "globe_vasturiano.js"
        loader_path = base / "apps" / "web" / "static" / "web" / "js" / "atlas_loader.js"

        globe_html = globe_html_path.read_text(encoding="utf-8")
        vasturiano_js = vasturiano_path.read_text(encoding="utf-8")
        loader_js = loader_path.read_text(encoding="utf-8")

        # Preloads for WebP globe texture and simplified GeoJSON
        self.assertRegex(
            globe_html,
            r'<link[^>]+rel="preload"[^>]+as="image"[^>]+earth-night\.webp',
        )
        self.assertRegex(
            globe_html,
            r'<link[^>]+rel="preload"[^>]+as="fetch"[^>]+countries_lite\.geojson[^"]*?\?v=\{\{\s*static_ver\s*\}\}',
        )

        # No eager d3.min.js <script> tag; versioned globe_vasturiano.js
        self.assertNotIn("vendor/d3.min.js", globe_html)
        self.assertIn("globe_vasturiano.js' %}?v={{ static_ver }}", globe_html)

        # Split APIs, stale-click sequence guard, and deferred history loader
        self.assertIn("/globe/risk-data?lite=1", globe_html)
        self.assertNotRegex(globe_html, r'ATLAS_CORE\.api\(\s*["\']/globe/risk-data["\']')
        self.assertIn("/globe/country/", globe_html)
        self.assertIn("_detailReqSeq", globe_html)
        self.assertIn("detailCache", globe_html)
        self.assertIn("ensureHistory", globe_html)

        # Monochrome viewport spinner replaces forced 3400ms lock
        self.assertIn('id="globe-spinner-overlay"', globe_html)
        self.assertIn(".globe-spinner-overlay", globe_html)
        self.assertNotIn("beginLongLoad(0, { minMs: 3400 })", globe_html)
        self.assertNotIn("minMs: 3400", globe_html)

        # Playback guards: never start 27-tick interval on failed history & cancel pending play on timeline close
        self.assertRegex(
            globe_html,
            r"await\s+this\.ensureHistory\(\)[\s\S]{0,220}!\s*this\.history[\s\S]{0,120}by_year",
        )
        self.assertRegex(
            globe_html,
            r"toggleTimeline\s*\(\s*forceState\s*\)[\s\S]{0,500}this\.playTimer\s*\|\|\s*this\._playPending",
        )

        # Voices tab error handler clears loading placeholder with stale-request guard
        self.assertRegex(
            globe_html,
            r"async\s+loadVoices\s*\([\s\S]*?catch\s*\([^)]*\)\s*\{[\s\S]{0,260}voiceReqId\s*!==\s*this\._voicesReqSeq[\s\S]{0,260}sumEl\.textContent",
        )

        # Cold-boot Arabic guard: track _renderedLang in selectCountry and guard atlas:lang listener
        self.assertRegex(
            globe_html,
            r"selectCountry\s*\([^)]*\)[\s\S]{0,600}this\._renderedLang\s*=\s*ATLAS_CORE\.lang",
        )
        self.assertRegex(
            globe_html,
            r'addEventListener\(\s*["\']atlas:lang["\'][\s\S]{0,800}G_PAGE\._renderedLang\s*!==\s*ATLAS_CORE\.lang[\s\S]{0,180}G_PAGE\.selectCountry\([\s\S]{0,180}translateDOM\(\s*["\']ar["\']\s*\)',
        )

        # Zero emojis across all modified frontend files
        emoji_re = self._emoji_re()
        for label, content in (
            ("globe.html", globe_html),
            ("globe_vasturiano.js", vasturiano_js),
            ("atlas_loader.js", loader_js),
        ):
            self.assertIsNone(emoji_re.search(content), f"Emoji detected in {label}")

        # Rendered /globe/ response check for an authenticated user
        User = get_user_model()
        user = User.objects.create_user(username="globe_speed_tester", password="pw")
        client = Client()
        client.force_login(user)
        resp = client.get("/globe/")
        self.assertEqual(resp.status_code, 200)
        rendered = resp.content.decode("utf-8")
        ver = settings.ATLAS_STATIC_VERSION
        self.assertIn("earth-night.webp", rendered)
        self.assertIn(f"countries_lite.geojson?v={ver}", rendered)
        self.assertIn(f"globe_vasturiano.js?v={ver}", rendered)
        self.assertIn('id="globe-spinner-overlay"', rendered)
        self.assertIsNone(
            re.search(r'<script[^>]+vendor/d3\.min\.js', rendered),
            "Eager d3.min.js script tag must not be emitted on /globe/",
        )

    def test_globe_vasturiano_uses_webp_pure_js_centroids_and_gpu_guards(self):
        base = Path(settings.BASE_DIR)
        js = (
            base / "apps" / "web" / "static" / "web" / "js" / "globe_vasturiano.js"
        ).read_text(encoding="utf-8")

        for asset in (
            "earth-night.webp",
            "earth-blue-marble.webp",
            "earth-dark.webp",
            "earth-topology.webp",
            "night-sky.webp",
            "countries_lite.geojson",
        ):
            self.assertIn(asset, js)

        for legacy in (
            "earth-night.jpg",
            "earth-blue-marble.jpg",
            "earth-dark.jpg",
            "earth-topology.png",
            "night-sky.png",
            "countries.geojson",
        ):
            self.assertNotIn(legacy, js)

        self.assertIn("computeRingCentroid", js)
        self.assertIn("setPixelRatio", js)
        self.assertIn("hoverD === self.hoverFeature", js)
        self.assertIn("vendor/d3.min.js", js)
        self.assertRegex(js, r"async\s+init\s*\(\s*dataset\s*,\s*preloadedGeo")
        self.assertRegex(js, r"onerror\s*=\s*\([^)]*\)\s*=>\s*\{[\s\S]{0,160}script\.remove\(\)")

    def test_atlas_loader_keeps_website_boot_but_excludes_globe_forced_lock(self):
        import re

        base = Path(settings.BASE_DIR)
        js = (
            base / "apps" / "web" / "static" / "web" / "js" / "atlas_loader.js"
        ).read_text(encoding="utf-8")

        self.assertIn("FULL_CYCLE_MIN_MS = 3400", js)
        self.assertIn("isWebsiteBoot", js)
        self.assertIn("isGlobePage", js)
        self.assertNotRegex(js, r"isWebsiteBoot\s*\|\|\s*isGlobePage")
        self.assertRegex(js, r"else\s+if\s*\(\s*isGlobePage\s*\)[\s\S]{0,240}hide\(true\)")


class SiteWideAssetLoadingTests(TestCase):
    def _authed_client(self, username: str) -> Client:
        User = get_user_model()
        user, _ = User.objects.get_or_create(username=username)
        client = Client()
        client.force_login(user)
        return client

    def test_globe_page_omits_unused_chart_galaxy_triangle_loader_and_sync_i18n(self):
        import re

        client = self._authed_client("sitewide_globe_tester")
        resp = client.get("/globe/")
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode("utf-8")

        for forbidden in (
            "chart.umd.min.js",
            "galaxy_card.css",
            "galaxy_card.js",
            "atlas_loader.css",
            "atlas_loader.js",
            'id="atlas-page-loader"',
        ):
            self.assertNotIn(forbidden, body, f"/globe/ should omit {forbidden}")

        self.assertIsNone(
            re.search(r'<script[^>]+i18n_full\.js', body),
            "/globe/ must not emit synchronous i18n_full.js script tag",
        )
        self.assertIn('id="globe-spinner-overlay"', body)

    def test_chart_and_galaxy_pages_include_only_what_they_need(self):
        import re

        client = self._authed_client("sitewide_matrix_tester")
        ver = settings.ATLAS_STATIC_VERSION

        # Overview: needs Chart.js + galaxy_card + atlas_loader (no sync i18n)
        ov_resp = client.get("/app/")
        self.assertEqual(ov_resp.status_code, 200)
        ov = ov_resp.content.decode("utf-8")
        self.assertIn("chart.umd.min.js", ov)
        self.assertIn(f"galaxy_card.css?v={ver}", ov)
        self.assertIn(f"galaxy_card.js?v={ver}", ov)
        self.assertIn(f"atlas_loader.css?v={ver}", ov)
        self.assertIn(f"atlas_loader.js?v={ver}", ov)
        self.assertIn('id="atlas-page-loader"', ov)
        self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', ov))

        # Analytics & Indexes: need Chart.js + atlas_loader, NO galaxy_card, NO sync i18n
        for route in ("/analytics/", "/indexes/"):
            resp = client.get(route)
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode("utf-8")
            self.assertIn("chart.umd.min.js", html, f"{route} needs chart.umd.min.js")
            self.assertIn(f"atlas_loader.css?v={ver}", html, f"{route} needs atlas_loader.css")
            self.assertNotIn("galaxy_card.css", html, f"{route} should omit galaxy_card.css")
            self.assertNotIn("galaxy_card.js", html, f"{route} should omit galaxy_card.js")
            self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', html), f"{route} should omit sync i18n")

        # Admin: needs Chart.js + galaxy_card + atlas_loader
        adm_resp = client.get("/admin-panel/")
        self.assertEqual(adm_resp.status_code, 200)
        adm = adm_resp.content.decode("utf-8")
        self.assertIn("chart.umd.min.js", adm)
        self.assertIn(f"galaxy_card.css?v={ver}", adm)
        self.assertIn(f"galaxy_card.js?v={ver}", adm)
        self.assertIn(f"atlas_loader.css?v={ver}", adm)
        self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', adm))

        # Wallet galaxy pages: need galaxy_card + atlas_loader, NO Chart.js
        for route in ("/wallet/inflation/", "/wallet/seasonal/", "/wallet/telegram/"):
            resp = client.get(route)
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode("utf-8")
            self.assertIn(f"galaxy_card.css?v={ver}", html, f"{route} needs galaxy_card.css")
            self.assertIn(f"galaxy_card.js?v={ver}", html, f"{route} needs galaxy_card.js")
            self.assertIn(f"atlas_loader.css?v={ver}", html, f"{route} needs atlas_loader.css")
            self.assertNotIn("chart.umd.min.js", html, f"{route} should omit chart.umd.min.js")
            self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', html))

        # Lightweight pages (ask, news, market, trust): NO Chart.js, NO galaxy_card, NO sync i18n
        for route in ("/wallet/ask/", "/news/", "/market/", "/trust/"):
            resp = client.get(route)
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode("utf-8")
            self.assertNotIn("chart.umd.min.js", html, f"{route} should omit chart.umd.min.js")
            self.assertNotIn("galaxy_card.css", html, f"{route} should omit galaxy_card.css")
            self.assertNotIn("galaxy_card.js", html, f"{route} should omit galaxy_card.js")
            self.assertIn(f"atlas_loader.css?v={ver}", html, f"{route} keeps atlas_loader.css")
            self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', html))

    def test_slim_api_consumers_never_fetch_full_globe_blob(self):
        base = Path(settings.BASE_DIR) / "apps" / "web" / "templates" / "web"

        ov = (base / "overview.html").read_text(encoding="utf-8")
        self.assertIn("/globe/country/", ov)
        self.assertNotRegex(ov, r'ATLAS_CORE\.api\(\s*["\']/globe/risk-data["\']')

        an = (base / "analytics.html").read_text(encoding="utf-8")
        self.assertIn("/globe/risk-data?lite=1", an)
        self.assertIn("/globe/country/", an)
        self.assertIn("detailCache", an)
        self.assertIn("_loadSeq", an)
        self.assertNotRegex(an, r'ATLAS_CORE\.api\(\s*["\']/globe/risk-data["\']')
        self.assertRegex(
            an,
            r"async\s+init\s*\(\s*\)\s*\{[\s\S]{0,160}await\s+ATLAS_CORE\.bootShared\(\)",
        )
        self.assertIn("encodeURIComponent(targetIso)", an)
        self.assertRegex(
            an,
            r"/globe/country/\$\{\s*encodeURIComponent\(targetIso\)\s*\}",
        )
        self.assertRegex(
            an,
            r"loadCountry\s*\(\s*iso\s*\)[\s\S]{0,260}this\._renderedLang\s*=\s*ATLAS_CORE\.lang",
        )
        self.assertRegex(
            an,
            r'addEventListener\(\s*["\']atlas:lang["\'][\s\S]{0,180}!\s*AN\._renderedLang\s*\|\|\s*AN\._renderedLang\s*===\s*ATLAS_CORE\.lang',
        )

        tr = (base / "trust.html").read_text(encoding="utf-8")
        self.assertIn("/globe/risk-data?meta_only=1", tr)
        self.assertNotRegex(tr, r'ATLAS_CORE\.api\(\s*["\']/globe/risk-data["\']')

    def test_core_js_lazy_loads_i18n_for_arabic_without_sync_tag(self):
        import re

        base = Path(settings.BASE_DIR)
        landing_tpl = (base / "apps" / "web" / "templates" / "web" / "landing.html").read_text(encoding="utf-8")
        base_tpl = (base / "apps" / "web" / "templates" / "web" / "base_app.html").read_text(encoding="utf-8")
        core_js = (base / "apps" / "web" / "static" / "web" / "js" / "core.js").read_text(encoding="utf-8")

        self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', landing_tpl))
        self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', base_tpl))
        self.assertIn('window.ATLAS_STATIC_VER = "{{ static_ver|escapejs }}"', base_tpl)
        self.assertIn('window.ATLAS_STATIC_VER = "{{ static_ver|escapejs }}"', landing_tpl)

        landing_resp = Client().get("/")
        self.assertEqual(landing_resp.status_code, 200)
        self.assertIsNone(re.search(r'<script[^>]+i18n_full\.js', landing_resp.content.decode("utf-8")))

        # Verify ensureI18n() idempotency, static version cache-busting, and onload/onerror cleanup
        self.assertRegex(core_js, r"ensureI18n\s*\(\s*\)\s*\{")
        self.assertIn("window.ATLAS_I18N_ENGINE", core_js)
        self.assertIn("_i18nPromise", core_js)
        self.assertIn("ATLAS_STATIC_VER", core_js)
        self.assertIn("/static/web/js/i18n_full.js?v=", core_js)
        self.assertRegex(
            core_js,
            r"ensureI18n[\s\S]{0,500}script\.onload[\s\S]{0,240}!\s*window\.ATLAS_I18N_ENGINE[\s\S]{0,120}_i18nPromise\s*=\s*null",
        )
        self.assertRegex(
            core_js,
            r"ensureI18n[\s\S]{0,900}onerror[\s\S]{0,160}_i18nPromise\s*=\s*null[\s\S]{0,120}script\.remove\(\)",
        )

        # Verify bootShared() awaits ensureI18n() for Arabic cold boot before applyLang()
        self.assertRegex(
            core_js,
            r'bootShared\s*\(\s*\)[\s\S]{0,700}if\s*\(\s*this\.lang\s*===\s*["\']ar["\']\s*\)\s*\{[\s\S]{0,120}await\s+this\.ensureI18n\(\)[\s\S]{0,120}\}[\s\S]{0,60}this\.applyLang\(\s*this\.lang\s*\)',
        )

        # Verify applyLang() sets RTL immediately and lazy-loads + applies translation + dispatches atlas:lang for Arabic
        self.assertRegex(
            core_js,
            r'applyLang\s*\(\s*lang\s*\)[\s\S]{0,900}this\.lang\s*===\s*["\']ar["\'][\s\S]{0,200}this\.ensureI18n\(\)\.then',
        )
        self.assertRegex(
            core_js,
            r'this\.ensureI18n\(\)\.then[\s\S]{0,240}if\s*\(\s*this\.lang\s*!==\s*["\']ar["\']\s*\)\s*return[\s\S]{0,240}startObserver\(\)[\s\S]{0,120}translateDOM\([\s\S]{0,180}dispatchEvent\(\s*new\s+CustomEvent\(\s*["\']atlas:lang["\']',
        )

        # Zero emojis in all modified templates and JS
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for rel in (
            "apps/web/templates/web/base_app.html",
            "apps/web/templates/web/landing.html",
            "apps/web/templates/web/pricing.html",
            "apps/web/templates/web/globe.html",
            "apps/web/static/web/js/core.js",
            "apps/web/templates/web/overview.html",
            "apps/web/templates/web/analytics.html",
            "apps/web/templates/web/trust.html",
        ):
            content = (base / rel).read_text(encoding="utf-8")
            self.assertIsNone(emoji_re.search(content), f"Emoji detected in {rel}")

    def test_midnight_steel_mercury_wallpaper_scope_and_local_three(self):
        """
        Fixed 3D Smoked Mercury wallpaper must render via local vendored Three.js
        across all workspace & pricing pages, while strictly excluding Landing (/),
        3D World Globe (/globe/), and Ask ATLAS AI Studio (/wallet/ask/).
        """
        import re

        ver = settings.ATLAS_STATIC_VERSION
        client = self._authed_client("mercury_wallpaper_tester")

        # 1. Excluded routes: Landing, Globe, Ask ATLAS AI Chat Agent
        for excluded in ("/", "/globe/", "/wallet/ask/"):
            resp = client.get(excluded)
            self.assertEqual(resp.status_code, 200, f"{excluded} did not return 200")
            html = resp.content.decode("utf-8")
            self.assertNotIn('id="mercury-bg-viewport"', html, f"{excluded} must omit mercury wallpaper viewport")
            self.assertNotIn("mercury_wallpaper.js", html, f"{excluded} must omit mercury_wallpaper.js")
            self.assertNotIn("cdn.jsdelivr.net/npm/three", html, f"{excluded} must not use external Three.js CDN")

        # Landing page must keep its Warm Stone light cyclorama (no data-theme="midnight-steel")
        landing_html = client.get("/").content.decode("utf-8")
        self.assertNotIn('data-theme="midnight-steel"', landing_html)

        # 2. Included routes: every remaining workspace & pricing page
        included_routes = (
            "/app/",
            "/analytics/",
            "/indexes/",
            "/news/",
            "/market/",
            "/wallet/inflation/",
            "/wallet/telegram/",
            "/wallet/seasonal/",
            "/trust/",
            "/pricing/",
            "/admin-panel/",
        )
        for route in included_routes:
            resp = client.get(route)
            self.assertEqual(resp.status_code, 200, f"{route} did not return 200")
            html = resp.content.decode("utf-8")
            self.assertIn('data-theme="midnight-steel"', html, f"{route} missing midnight-steel theme")
            self.assertIn('id="mercury-bg-viewport"', html, f"{route} missing mercury wallpaper viewport")
            self.assertIn(f"mercury_wallpaper.js?v={ver}", html, f"{route} missing versioned mercury_wallpaper.js")
            self.assertIn("vendor/three/three.module.js", html, f"{route} must use local vendored Three.js")
            self.assertNotIn("cdn.jsdelivr.net/npm/three", html, f"{route} must not reference external jsDelivr CDN")

        # Workspace shell must start with sidebar closed by default and never trap .sidebar inside .app-shell stacking context
        app_html = client.get("/app/").content.decode("utf-8")
        self.assertIn("sidebar-collapsed", app_html)
        self.assertIn('aria-expanded="false"', app_html)
        studio_css = (Path(settings.BASE_DIR) / "apps" / "web" / "static" / "web" / "css" / "studio.css").read_text(encoding="utf-8")
        self.assertNotRegex(studio_css, r'body\[data-theme="midnight-steel"\]\s*\.app-shell\s*\{[^}]*z-index\s*:')

        # 3. Verify static module exists and has zero emojis & shadowMap optimization
        wp_js = (Path(settings.BASE_DIR) / "apps" / "web" / "static" / "web" / "js" / "mercury_wallpaper.js").read_text(encoding="utf-8")
        self.assertIn("shadowMap.autoUpdate = false", wp_js)
        self.assertIsNone(re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]").search(wp_js))



