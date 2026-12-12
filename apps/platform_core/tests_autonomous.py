"""
ATLAS Autonomous Self-Evolving Platform — TDD Test Suite
Covers all 7 Pillars & all 5 Review Focus failure modes without requiring external API keys.
"""
from datetime import timedelta
import hashlib
import hmac
import json
from pathlib import Path
import tempfile

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from apps.warehouse.models import Country, IndicatorMetadata, MacroObservation
from apps.realtime.models import CommodityLivePrice, NewsHeadline

User = get_user_model()


class AutonomousPlatformCoreTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        egy = Country.objects.create(
            iso3="EGY", iso2="EG", name="Egypt", region="MENA",
            income_group="Lower middle income", capital="Cairo", latitude=30.04, longitude=31.23,
        )
        tur = Country.objects.create(
            iso3="TUR", iso2="TR", name="Turkiye", region="Europe & Central Asia",
            income_group="Upper middle income", capital="Ankara", latitude=39.93, longitude=32.85,
        )
        cpi = IndicatorMetadata.objects.create(
            indicator_code="FP.CPI.TOTL.ZG", name="Inflation CPI (%)", category="inflation", source="WDI",
        )
        gdp = IndicatorMetadata.objects.create(
            indicator_code="NY.GDP.MKTP.KD.ZG", name="GDP Growth (%)", category="economy", source="WDI",
        )
        MacroObservation.objects.create(country=egy, indicator=cpi, year=2024, value=28.3, source="WDI")
        MacroObservation.objects.create(country=egy, indicator=gdp, year=2024, value=2.4, source="WDI")
        MacroObservation.objects.create(country=tur, indicator=cpi, year=2024, value=48.0, source="WDI")
        MacroObservation.objects.create(country=tur, indicator=gdp, year=2024, value=3.1, source="WDI")

        now = timezone.now()
        CommodityLivePrice.objects.create(symbol="GC=F", name="Gold Spot", price=3050.0, currency="USD", change_24h_pct=1.1, timestamp=now)
        CommodityLivePrice.objects.create(symbol="BZ=F", name="Brent Crude Oil", price=82.0, currency="USD", change_24h_pct=0.8, timestamp=now)
        CommodityLivePrice.objects.create(symbol="EGP=X", name="USD / EGP", price=50.9, currency="EGP", change_24h_pct=0.2, timestamp=now)
        CommodityLivePrice.objects.create(symbol="HG=F", name="Industrial Copper", price=4.45, currency="USD", change_24h_pct=1.4, timestamp=now)
        NewsHeadline.objects.create(
            title="Red Sea freight costs jump amid Gulf shipping tension",
            source="Reuters", url="https://example.com/rs-auto", location="Egypt (EGY)",
            published_at=now, topic_cluster="Shipping", is_relevant=True,
        )
        call_command("seed_atlas_v2_demo")

    def test_task1_autonomous_models_ids_flags_learning_and_org_subscriptions(self):
        """Task 1 RED->GREEN: verifies all 8 new autonomous models, ID generators, flags & Org subscriptions."""
        from apps.platform_core.models import (
            AgentLearningMemory,
            AutonomousRelease,
            FeatureFlag,
            ForecastPredictionLog,
            NewsSourceConfig,
            Organization,
            RAGKnowledgeDocument,
            ResearchExperiment,
            SubscriptionPlan,
            UserSubscription,
        )

        # NewsSourceConfig empirical trust weight defaults to 1.0
        src = NewsSourceConfig.objects.create(name="TestWire", rss_url="https://example.com/rss")
        self.assertAlmostEqual(src.empirical_trust_weight, 1.0)

        # FeatureFlag safe default & DB toggle
        self.assertFalse(FeatureFlag.is_active("enforce_subscription_paywalls", default=False))
        FeatureFlag.objects.create(key="enforce_subscription_paywalls", name="Paywalls", is_enabled=True)
        self.assertTrue(FeatureFlag.is_active("enforce_subscription_paywalls", default=False))

        # Sequential release & experiment IDs
        self.assertEqual(AutonomousRelease.generate_next_id(), "REL-0001")
        rel = AutonomousRelease.objects.create(
            release_id=AutonomousRelease.generate_next_id(),
            category="bug_fix",
            title="Fix mobile header overflow",
            summary="Adjusted header padding at 375px",
        )
        self.assertEqual(rel.release_id, "REL-0001")
        self.assertEqual(AutonomousRelease.generate_next_id(), "REL-0002")

        self.assertEqual(ResearchExperiment.generate_next_id(), "EXP-0001")
        exp = ResearchExperiment.objects.create(
            experiment_id=ResearchExperiment.generate_next_id(),
            paper_title="Mixed-Frequency MIDAS GDP Nowcasting",
            horizon="monthly",
            challenger_algorithm="MIDAS-Ridge",
            champion_mae=2.2,
            challenger_mae=1.7,
            verdict="promoted",
        )
        self.assertEqual(exp.experiment_id, "EXP-0001")

        # Persistent Living RAG doc & ForecastPredictionLog
        doc = RAGKnowledgeDocument.objects.create(
            doc_key="country:EGY",
            doc_type="country_dossier",
            country_iso3="EGY",
            title="Egypt Economic Dossier",
            content_en="Egypt CPI and Suez Canal corridor context.",
        )
        self.assertEqual(doc.embedding_source, "local_hash")

        fc = ForecastPredictionLog.objects.create(
            horizon="hourly",
            country_iso3="EGY",
            target_metric="gold_21k",
            predicted_low=4300.0,
            predicted_mid=4350.0,
            predicted_high=4400.0,
            target_due_at=timezone.now() + timedelta(hours=1),
        )
        self.assertIsNone(fc.verified_at)

        # AgentLearningMemory durable self-improvement store
        mem = AgentLearningMemory.objects.create(
            agent_name="CodeReview-Guardian",
            lesson_type="coding_rule",
            outcome="coderabbit_finding",
            scope_key="/globe/",
            lesson_text="Always preserve dir=rtl compatibility when editing floating drawers.",
            confidence_score=0.92,
        )
        self.assertTrue(mem.is_active)

        # User-scoped & Organization-scoped subscriptions
        plan_pro = SubscriptionPlan.objects.create(
            slug="pro_household_t1", name_en="Pro Household", price_usd_monthly=4.99, billing_scope="user",
        )
        plan_uni = SubscriptionPlan.objects.create(
            slug="university_campus_t1", name_en="University Campus", price_usd_monthly=99.0, billing_scope="organization",
        )
        u = User.objects.get(username="citizen_demo")
        org = Organization.objects.first()
        sub_u = UserSubscription.objects.create(user=u, plan=plan_pro, status="active")
        sub_o = UserSubscription.objects.create(organization=org, plan=plan_uni, status="active")
        self.assertEqual(sub_u.plan.slug, "pro_household_t1")
        self.assertEqual(sub_o.organization_id, org.id)
