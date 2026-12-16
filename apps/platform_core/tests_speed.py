"""
Speed optimization test suite for ATLAS static caching and cache-busting.
"""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase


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
