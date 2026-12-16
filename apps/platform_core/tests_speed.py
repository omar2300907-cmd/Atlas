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
        self.assertIn(f"i18n_full.js?v={ver}", app_body)
        self.assertIn(f"core.js?v={ver}", app_body)
        self.assertIn(f"galaxy_card.js?v={ver}", app_body)
        self.assertIn(f'window.ATLAS_STATIC_VER = "{ver}"', app_body)

        brief_resp = client.get("/brief/EGY/")
        self.assertEqual(brief_resp.status_code, 200)
        brief_body = brief_resp.content.decode("utf-8")
        self.assertIn(f"atlas_loader.css?v={ver}", brief_body)
        self.assertIn(f"atlas_loader.js?v={ver}", brief_body)
        self.assertIn(f"i18n_full.js?v={ver}", brief_body)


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
