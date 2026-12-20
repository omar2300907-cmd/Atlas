import io
import json
import urllib.error
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.realtime.models import CommodityLivePrice, NewsHeadline


class TruthAuditorAndLearningMemoryTests(TestCase):
    def setUp(self):
        now = timezone.now()
        CommodityLivePrice.objects.create(
            symbol="GC=F", name="Gold Spot", price=3670.0, currency="USD", change_24h_pct=0.4, timestamp=now
        )
        CommodityLivePrice.objects.create(
            symbol="BZ=F", name="Brent Crude Oil", price=87.80, currency="USD", change_24h_pct=-0.8, timestamp=now
        )
        CommodityLivePrice.objects.create(
            symbol="EGP=X", name="USD / EGP", price=54.09, currency="EGP", change_24h_pct=0.1, timestamp=now
        )
        CommodityLivePrice.objects.create(
            symbol="TRY=X", name="USD / TRY", price=51.36, currency="TRY", change_24h_pct=0.2, timestamp=now
        )
        CommodityLivePrice.objects.create(
            symbol="EURUSD=X", name="EUR / USD", price=1.0669, currency="USD", change_24h_pct=-0.3, timestamp=now
        )

    def test_fuzzy_news_source_matching_calibrates_weights_and_feeds_forecaster(self):
        from apps.platform_core.models import ForecastPredictionLog, NewsSourceConfig
        from src.forecasting.multi_horizon import _compute_news_activity_signal
        from src.forecasting.truth_auditor import audit_matured_predictions, match_news_source_config

        now = timezone.now()
        bbc = NewsSourceConfig.objects.create(
            name="BBC Business & Middle East",
            rss_url="https://bbc.example/rss",
            trust_tier="confirmed",
            empirical_trust_weight=1.0,
        )
        aj = NewsSourceConfig.objects.create(
            name="Al Jazeera Economy",
            rss_url="https://aj.example/rss",
            trust_tier="confirmed",
            empirical_trust_weight=1.0,
        )

        self.assertEqual(match_news_source_config("BBC World").id, bbc.id)
        self.assertEqual(match_news_source_config("Al Jazeera").id, aj.id)

        h_bbc = NewsHeadline.objects.create(
            title="Egypt oil supply rebound lifts Brent prices",
            source="BBC World",
            url="https://bbc.example/1",
            location="Egypt (EGY)",
            published_at=now - timedelta(hours=3),
            topic_cluster="Oil",
            is_relevant=True,
        )
        h_aj = NewsHeadline.objects.create(
            title="Rumor claims gold collapsing sharply",
            source="Al Jazeera",
            url="https://aj.example/1",
            location="Egypt (EGY)",
            published_at=now - timedelta(hours=3),
            topic_cluster="Gold",
            is_relevant=True,
        )

        # BBC matched reality (baseline 85.0 -> actual 87.80 = UP, news_signal='up')
        ForecastPredictionLog.objects.create(
            horizon="hourly",
            country_iso3="EGY",
            target_metric="brent_oil",
            predicted_low=86.0,
            predicted_mid=87.5,
            predicted_high=89.0,
            baseline_value=85.0,
            target_due_at=now - timedelta(minutes=10),
            triggering_news_ids=[h_bbc.id],
            news_signal_direction="up",
        )
        # Al Jazeera missed reality (baseline 3600 -> actual 3670 = UP, news_signal='down')
        ForecastPredictionLog.objects.create(
            horizon="hourly",
            country_iso3="EGY",
            target_metric="gold_spot",
            predicted_low=3500.0,
            predicted_mid=3550.0,
            predicted_high=3590.0,
            baseline_value=3600.0,
            target_due_at=now - timedelta(minutes=10),
            triggering_news_ids=[h_aj.id],
            news_signal_direction="down",
        )

        res = audit_matured_predictions(now=now)
        self.assertGreaterEqual(len(res["weight_adjustments"]), 2)
        bbc.refresh_from_db()
        aj.refresh_from_db()
        self.assertGreater(bbc.empirical_trust_weight, 1.0)
        self.assertLess(aj.empirical_trust_weight, 1.0)

        # Multi-horizon news signal should also recognize matched brand weights without crashing
        sig = _compute_news_activity_signal("EGY")
        self.assertGreaterEqual(sig["headline_count"], 2)

    def test_daily_country_risk_resolves_chronic_hardship_pct_and_verifies(self):
        from apps.platform_core.models import ForecastPredictionLog
        from src.early_warning.chronic_hardship import load_chronic_dossiers
        from src.forecasting.multi_horizon import _baseline_macro
        from src.forecasting.truth_auditor import audit_matured_predictions

        now = timezone.now()
        dossiers = (load_chronic_dossiers() or {}).get("countries", {})
        egy_dos = dossiers.get("EGY") or {}
        expected_pct = float(egy_dos["chronic_hardship_pct"])

        base = _baseline_macro("EGY")
        self.assertAlmostEqual(base["risk_baseline"], round(expected_pct, 2), places=2)

        fc = ForecastPredictionLog.objects.create(
            horizon="daily",
            country_iso3="EGY",
            target_metric="country_risk",
            predicted_low=max(0.0, expected_pct - 5.0),
            predicted_mid=expected_pct,
            predicted_high=min(100.0, expected_pct + 5.0),
            baseline_value=expected_pct,
            target_due_at=now - timedelta(minutes=10),
            news_signal_direction="neutral",
        )

        res = audit_matured_predictions(now=now)
        self.assertEqual(res["verified_count"], 1)
        fc.refresh_from_db()
        self.assertIsNotNone(fc.verified_at)
        self.assertAlmostEqual(fc.actual_value, round(expected_pct, 4), places=2)
        self.assertTrue(fc.within_band)

    def test_pegged_gulf_economies_do_not_log_bogus_eurusd_fx_forecasts(self):
        from apps.platform_core.models import ForecastPredictionLog
        from src.forecasting.multi_horizon import generate_multi_horizon_forecasts

        sau = generate_multi_horizon_forecasts("SAU", persist=True, fetch_fred=False)
        are = generate_multi_horizon_forecasts("ARE", persist=True, fetch_fred=False)
        egy = generate_multi_horizon_forecasts("EGY", persist=True, fetch_fred=False)

        self.assertFalse(any(x["target_metric"] == "fx_rate" for x in sau["hourly"]))
        self.assertFalse(any(x["target_metric"] == "fx_rate" for x in are["hourly"]))
        self.assertFalse(ForecastPredictionLog.objects.filter(country_iso3__in=["SAU", "ARE"], target_metric="fx_rate").exists())

        egy_fx = [x for x in egy["hourly"] if x["target_metric"] == "fx_rate"]
        self.assertEqual(len(egy_fx), 1)
        self.assertEqual(egy_fx[0]["unit"], "EGP=X")

    def test_distilled_agent_learning_deduplicates_global_misses_adapts_band_and_tracks_times_applied(self):
        from apps.platform_core.models import AgentLearningMemory, ForecastPredictionLog
        from src.agents.release_manager import get_relevant_agent_learnings, record_agent_learning
        from src.forecasting.multi_horizon import generate_multi_horizon_forecasts
        from src.forecasting.truth_auditor import (
            audit_matured_predictions,
            consolidate_truth_auditor_learnings,
            get_learned_band_multiplier,
        )

        now = timezone.now()
        # Capture baseline uncalibrated oil band width
        base_out = generate_multi_horizon_forecasts("EGY", persist=False, fetch_fred=False)
        base_oil = next(x for x in base_out["hourly"] if x["target_metric"] == "brent_oil")
        base_width = base_oil["predicted_high"] - base_oil["predicted_low"]

        # Create 5 simultaneous brent_oil misses across 5 countries (the exact live bug!)
        for iso in ("EGY", "ARE", "SAU", "USA", "TUR"):
            ForecastPredictionLog.objects.create(
                horizon="hourly",
                country_iso3=iso,
                target_metric="brent_oil",
                predicted_low=89.0,
                predicted_mid=90.4,
                predicted_high=91.8,
                baseline_value=90.0,
                target_due_at=now - timedelta(minutes=10),
                news_signal_direction="up",
            )

        res = audit_matured_predictions(now=now)
        self.assertEqual(res["verified_count"], 5)

        # Must distill into ONE single global:brent_oil:hourly rule (NOT 5 duplicate rows!)
        oil_rules = AgentLearningMemory.objects.filter(
            agent_name="TruthAuditor-Agent",
            lesson_type="forecasting_rule",
            scope_key="global:brent_oil:hourly",
        )
        self.assertEqual(oil_rules.count(), 1)
        rule = oil_rules.first()
        self.assertIn("band_mult=", rule.lesson_text)
        self.assertEqual(AgentLearningMemory.objects.filter(agent_name="TruthAuditor-Agent").count(), 1)

        # Learned band multiplier must widen > 1.0 and be bounded <= 1.85
        mult = get_learned_band_multiplier("EGY", "brent_oil", "hourly", mark_applied=False)
        self.assertGreater(mult, 1.05)
        self.assertLessEqual(mult, 1.85)

        # Forecaster applies the learned multiplier and increments times_applied when persisting
        cal_out = generate_multi_horizon_forecasts("EGY", persist=True, fetch_fred=False)
        cal_oil = next(x for x in cal_out["hourly"] if x["target_metric"] == "brent_oil")
        cal_width = cal_oil["predicted_high"] - cal_oil["predicted_low"]
        self.assertGreater(cal_width, base_width * 1.05)

        rule.refresh_from_db()
        self.assertGreaterEqual(rule.times_applied, 1)

        # get_relevant_agent_learnings defaults to mark_applied=False, and increments on mark_applied=True
        dna = record_agent_learning(
            agent_name="ATLAS-UI-Searcher",
            lesson_type="gui_rule",
            outcome="deployed_success",
            scope_key="KPI-CARD-DNA-V1",
            lesson_text="Keep all KPI cards monochrome obsidian starlight.",
            confidence_score=0.98,
        )
        before_read = dna.times_applied
        get_relevant_agent_learnings(limit=10)
        dna.refresh_from_db()
        self.assertEqual(dna.times_applied, before_read)

        get_relevant_agent_learnings(limit=10, mark_applied=True)
        dna.refresh_from_db()
        self.assertEqual(dna.times_applied, before_read + 1)

        # Consolidation compacts legacy per-country raw tick rows without touching non-TruthAuditor rules
        for idx, iso in enumerate(("ARE", "SAU", "TUR")):
            AgentLearningMemory.objects.create(
                agent_name="TruthAuditor-Agent",
                lesson_type="forecasting_rule",
                outcome="miss_corrected",
                scope_key=iso,
                lesson_text=f"Forecast miss on {iso} brent_oil (hourly): predicted [88.5{idx}, 90.4, 92.3] vs observed 87.80.",
                evidence_ref=f"FC-LEGACY-{idx}",
                confidence_score=0.90,
                is_active=True,
            )
        comp = consolidate_truth_auditor_learnings()
        self.assertGreaterEqual(comp["legacy_removed"], 3)
        self.assertTrue(AgentLearningMemory.objects.filter(id=dna.id, is_active=True).exists())
        self.assertEqual(
            AgentLearningMemory.objects.filter(agent_name="TruthAuditor-Agent", scope_key__in=["ARE", "SAU", "TUR"]).count(),
            0,
        )

    def test_autonomous_engineer_retries_truncated_json_and_transient_503(self):
        from src.agents import autonomous_engineer as ae

        # 1. Truncated JSON on first call -> recovers on retry
        calls = {"n": 0}

        def fake_llm(sys_p, usr_p, role="coder"):
            calls["n"] += 1
            if calls["n"] == 1:
                return '{"summary": "broken", "edits": [{"path": "apps/web/templates/web/trust.html", "target": "unterminated'
            return json.dumps({
                "summary": "Valid dry-run patch after JSON retry",
                "feature_flag_key": "ui_test_flag",
                "learned_rules": [],
                "edits": [
                    {
                        "path": "apps/web/templates/web/trust.html",
                        "target": "tr-mh-section",
                        "replacement": "tr-mh-section",
                    }
                ],
            })

        with patch.object(ae, "call_cloud_coding_llm", side_effect=fake_llm):
            out = ae.run_autonomous_engineer_cli(
                mode="competitor-gui",
                payload_json=json.dumps({"target_page": "/trust/", "title": "Test JSON retry", "ui_only": True}),
                dry_run=True,
                repo_root=Path(__file__).resolve().parents[2],
            )
        self.assertEqual(calls["n"], 2)
        self.assertTrue(out["dry_run"])
        self.assertEqual(out["plan"]["summary"], "Valid dry-run patch after JSON retry")

        # 2. Transient Gemini HTTP 503 -> retries and succeeds cleanly
        http_calls = {"n": 0}

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({
                    "candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]
                }).encode("utf-8")

        def fake_urlopen(req, timeout=60):
            http_calls["n"] += 1
            if http_calls["n"] == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 503, "Service Unavailable", {}, io.BytesIO(b'{"error":{"code":503}}')
                )
            return FakeResp()

        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key", "GITHUB_TOKEN": ""}, clear=False):
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                with patch("time.sleep", return_value=None):
                    txt = ae.call_cloud_coding_llm("sys", "usr", role="coder")
        self.assertEqual(txt, '{"ok": true}')
        self.assertEqual(http_calls["n"], 2)
