"""
ATLAS Graduation-Safe Subscription Billing & Entitlement Engine
===============================================================
Provides 4 SaaS tiers (Free Citizen, Pro Household, Institutional Analyst,
and Organization-level University Campus), Stripe Checkout + HMAC Webhook
integration with zero-cost sandbox preview fallback, Organization inheritance
for students/faculty, and an OFF-by-default `enforce_subscription_paywalls`
FeatureFlag so university demos remain 100% frictionless until switched ON.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional, Tuple

from django.conf import settings
from django.utils import timezone

DEFAULT_PLANS: List[Dict[str, Any]] = [
    {
        "slug": "free_citizen",
        "name_en": "Free Citizen",
        "name_ar": "المواطن المجاني",
        "tagline_en": "Essential everyday inflation, 3D Globe, gold carats, and verified news protection.",
        "tagline_ar": "الحماية اليومية الأساسية من التضخم والكرة الأرضية وعيارات الذهب والأخبار الموثقة.",
        "price_usd_monthly": 0.0,
        "price_egp_monthly": 0.0,
        "billing_scope": "user",
        "ask_ai_daily_limit": 15,
        "sort_order": 1,
        "features_json": [
            "3D World Globe & 222-Country Risk Monitor",
            "Live Gold Carats (24K/22K/21K/18K), FX & Oil Indexes",
            "Verified News & Household Bill Impact Feed",
            "Public Track Record & News-vs-Reality Audits",
            "15 Ask ATLAS AI Questions / Day",
        ],
    },
    {
        "slug": "pro_household",
        "name_en": "Pro Household",
        "name_ar": "الأسرة الاحترافية",
        "tagline_en": "Unlimited AI household advisor, hourly gold/FX buy-or-wait alerts, and Telegram Wallet Pro.",
        "tagline_ar": "مستشار ذكاء اصطناعي غير محدود وتنبيهات الذهب والعملة الساعية وبوت تليجرام الاحترافي.",
        "price_usd_monthly": 4.99,
        "price_egp_monthly": 249.0,
        "billing_scope": "user",
        "ask_ai_daily_limit": -1,
        "sort_order": 2,
        "features_json": [
            "Everything in Free Citizen",
            "Unlimited Ask ATLAS AI with Living Hybrid RAG",
            "Hourly Gold, FX & Oil Forecast Bands (+2h/+24h)",
            "Proactive Telegram Wallet & Price Drop Alerts",
            "Custom Family Basket & Inflation Shield Stress Tests",
        ],
    },
    {
        "slug": "institutional_analyst",
        "name_en": "Institutional Analyst",
        "name_ar": "المحلل المؤسسي",
        "tagline_en": "MIDAS Real-Time GDP nowcasts, multi-horizon API/CSV briefs, Shock Studio, and Quant Research access.",
        "tagline_ar": "التنبؤ اللحظي للناتج المحلي (MIDAS) وتقارير البيانات واستوديو الصدمات وأبحاث التنبؤ.",
        "price_usd_monthly": 29.0,
        "price_egp_monthly": 1450.0,
        "billing_scope": "user",
        "ask_ai_daily_limit": -1,
        "sort_order": 3,
        "features_json": [
            "Everything in Pro Household",
            "MIDAS Real-Time GDP Proxy Breakdown (Copper/Oil/Equities/News)",
            "Multi-Horizon Forecasting API & One-Click CSV/PDF Briefs",
            "Global Shock Studio, What-If Simulator & Debt Health Check",
            "Priority Access to Quant Research Champion Models",
        ],
    },
    {
        "slug": "university_campus",
        "name_en": "University Campus",
        "name_ar": "الحرم الجامعي والمؤسسات",
        "tagline_en": "Organization-wide licensing covering all faculty, classrooms, and students under one plan.",
        "tagline_ar": "ترخيص مؤسسي شامل يغطي جميع الأساتذة والفصول والطلاب ضمن اشتراك واحد.",
        "price_usd_monthly": 99.0,
        "price_egp_monthly": 4950.0,
        "billing_scope": "organization",
        "ask_ai_daily_limit": -1,
        "sort_order": 4,
        "features_json": [
            "Unlimited Faculty & Student Seats Inherited Automatically",
            "Interactive Macroeconomics Crisis Simulation Teaching Lab",
            "Multi-Tenant Organization Portal & Classroom Leaderboards",
            "Full Institutional MIDAS GDP, Shock Studio & AI RAG Access",
            "Dedicated Academic Support & Track Record Exports",
        ],
    },
]

FEATURE_TIER_REQUIREMENTS: Dict[str, set] = {
    "unlimited_ai": {"pro_household", "institutional_analyst", "university_campus"},
    "hourly_alerts": {"pro_household", "institutional_analyst", "university_campus"},
    "institutional_export": {"institutional_analyst", "university_campus"},
    "midas_api": {"institutional_analyst", "university_campus"},
    "shock_studio": {"institutional_analyst", "university_campus"},
    "campus_lab": {"university_campus"},
}


def seed_default_plans_and_flags() -> None:
    """Idempotently seeds the 4 ATLAS SaaS plans and the OFF-by-default paywall FeatureFlag."""
    from apps.platform_core.models import FeatureFlag, SubscriptionPlan

    for spec in DEFAULT_PLANS:
        SubscriptionPlan.objects.update_or_create(
            slug=spec["slug"],
            defaults={
                "name_en": spec["name_en"],
                "name_ar": spec["name_ar"],
                "tagline_en": spec["tagline_en"],
                "tagline_ar": spec["tagline_ar"],
                "price_usd_monthly": spec["price_usd_monthly"],
                "price_egp_monthly": spec["price_egp_monthly"],
                "billing_scope": spec["billing_scope"],
                "ask_ai_daily_limit": spec["ask_ai_daily_limit"],
                "sort_order": spec["sort_order"],
                "features_json": spec["features_json"],
                "is_active": True,
            },
        )

    FeatureFlag.objects.get_or_create(
        key="enforce_subscription_paywalls",
        defaults={
            "name": "Enforce Subscription Paywalls",
            "description": "Graduation-safe kill switch: OFF by default so all demo and thesis evaluators access every workspace freely; flip ON to enforce paid tier entitlements.",
            "is_enabled": False,
            "rollout_tier": "all",
            "created_by_agent": "ATLAS-Billing",
        },
    )


def get_effective_subscription(user) -> Dict[str, Any]:
    """
    Resolves the highest active subscription for `user`, checking BOTH direct personal
    UserSubscription rows AND inherited Organization-level subscriptions (e.g., university_campus).
    """
    from apps.platform_core.models import (
        FeatureFlag,
        OrganizationMembership,
        SubscriptionPlan,
        UserSubscription,
    )

    seed_default_plans_and_flags()
    paywall_on = FeatureFlag.is_active("enforce_subscription_paywalls", default=False)

    candidates: List[Tuple[float, str, Optional[str], SubscriptionPlan, str]] = []

    if user and getattr(user, "is_authenticated", False):
        # 1. Personal active/trialing subscriptions
        for sub in UserSubscription.objects.filter(
            user=user, status__in=["active", "trialing"]
        ).select_related("plan"):
            candidates.append((float(sub.plan.price_usd_monthly), "user", None, sub.plan, sub.status))

        # 2. Inherited Organization-level subscriptions (e.g. MIU university_campus)
        org_ids = list(
            OrganizationMembership.objects.filter(
                user=user, is_active=True, organization__is_active=True
            ).values_list("organization_id", flat=True)
        )
        if org_ids:
            for osub in UserSubscription.objects.filter(
                organization_id__in=org_ids, status__in=["active", "trialing"]
            ).select_related("plan", "organization"):
                candidates.append((
                    float(osub.plan.price_usd_monthly),
                    "organization",
                    osub.organization.name if osub.organization else None,
                    osub.plan,
                    osub.status,
                ))

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        _, source, org_name, plan, status = candidates[0]
    else:
        plan = SubscriptionPlan.objects.filter(slug="free_citizen").first()
        source = "default_free"
        org_name = None
        status = "active"

    return {
        "plan_slug": plan.slug if plan else "free_citizen",
        "plan_name_en": plan.name_en if plan else "Free Citizen",
        "plan_name_ar": plan.name_ar if plan else "المواطن المجاني",
        "billing_scope": plan.billing_scope if plan else "user",
        "price_usd_monthly": plan.price_usd_monthly if plan else 0.0,
        "price_egp_monthly": plan.price_egp_monthly if plan else 0.0,
        "ask_ai_daily_limit": plan.ask_ai_daily_limit if plan else 15,
        "features": plan.features_json if plan else [],
        "source": source,
        "organization_name": org_name,
        "status": status,
        "paywall_enforced": paywall_on,
    }


def check_entitlement(user, feature_key: str) -> Tuple[bool, str]:
    """
    Graduation-safe entitlement guard:
      1. When `enforce_subscription_paywalls` FeatureFlag is OFF -> ALWAYS allowed.
      2. Admins and `*_demo` presentation accounts -> ALWAYS exempt.
      3. Otherwise checks effective subscription (including Organization inheritance!).
    """
    from apps.platform_core.models import FeatureFlag

    if not FeatureFlag.is_active("enforce_subscription_paywalls", default=False):
        return True, "paywall_disabled"

    if user and getattr(user, "is_authenticated", False):
        if getattr(user, "is_superuser", False) or (user.username or "").endswith("_demo"):
            return True, "exempt_account"
        prof = getattr(user, "atlas_profile", None)
        if prof and prof.role == "admin":
            return True, "exempt_account"

    req_tiers = FEATURE_TIER_REQUIREMENTS.get((feature_key or "").strip().lower())
    if not req_tiers:
        return True, "included_in_free"

    eff = get_effective_subscription(user)
    if eff["plan_slug"] in req_tiers:
        return True, f"entitled_via_{eff['source']}:{eff['plan_slug']}"
    return False, f"upgrade_required:needs_{'_or_'.join(sorted(req_tiers))}"


def create_checkout_session(
    user,
    plan_slug: str,
    organization_id: Optional[int] = None,
    success_url: str = "",
    cancel_url: str = "",
) -> Dict[str, Any]:
    """
    Starts a real Stripe Checkout Session when STRIPE_SECRET_KEY & stripe_price_id are configured,
    or cleanly activates a zero-cost Sandbox Preview subscription otherwise.
    """
    from apps.platform_core.models import Organization, OrganizationMembership, SubscriptionPlan, UserSubscription

    seed_default_plans_and_flags()
    plan = SubscriptionPlan.objects.filter(slug=(plan_slug or "").strip(), is_active=True).first()
    if not plan:
        raise ValueError(f"Unknown or inactive subscription plan '{plan_slug}'.")

    target_org = None
    if plan.billing_scope == "organization":
        if organization_id:
            target_org = Organization.objects.filter(id=organization_id, is_active=True).first()
        else:
            mem = OrganizationMembership.objects.filter(
                user=user, is_active=True, organization__is_active=True
            ).select_related("organization").first()
            target_org = mem.organization if mem else Organization.objects.filter(is_active=True).first()

    stripe_key = (getattr(settings, "STRIPE_SECRET_KEY", "") or "").strip()
    if stripe_key and plan.stripe_price_id:
        try:
            import stripe
            stripe.api_key = stripe_key
            session = stripe.checkout.Session.create(
                mode="subscription",
                line_items=[{"price": plan.stripe_price_id, "quantity": 1}],
                success_url=success_url or "https://atlasecon.tech/pricing/?checkout=success",
                cancel_url=cancel_url or "https://atlasecon.tech/pricing/?checkout=canceled",
                client_reference_id=str(user.id),
                metadata={
                    "user_id": str(user.id),
                    "plan_slug": plan.slug,
                    "organization_id": str(target_org.id) if target_org else "",
                },
            )
            return {
                "mode": "stripe_live",
                "status": "checkout_created",
                "plan_slug": plan.slug,
                "checkout_url": session.url,
                "message": "Redirecting to secure Stripe Checkout.",
            }
        except Exception as exc:
            # Clean fallback to sandbox preview if Stripe API or key rejects
            fallback_note = f"Stripe unavailable ({exc}); activated sandbox preview."
    else:
        fallback_note = "Stripe sandbox preview active (no credit card charged)."

    period_end = timezone.now() + timedelta(days=30)
    if plan.billing_scope == "organization" and target_org is not None:
        UserSubscription.objects.filter(organization=target_org, status__in=["active", "trialing"]).update(status="canceled")
        sub = UserSubscription.objects.create(
            organization=target_org,
            plan=plan,
            status="active",
            stripe_subscription_id=f"sandbox_org_{target_org.id}_{int(time.time())}",
            current_period_end=period_end,
        )
    else:
        UserSubscription.objects.filter(user=user, status__in=["active", "trialing"]).update(status="canceled")
        sub = UserSubscription.objects.create(
            user=user,
            plan=plan,
            status="active",
            stripe_subscription_id=f"sandbox_usr_{user.id}_{int(time.time())}",
            current_period_end=period_end,
        )

    return {
        "mode": "sandbox_preview",
        "status": sub.status,
        "subscription_id": sub.id,
        "plan_slug": plan.slug,
        "plan_name_en": plan.name_en,
        "checkout_url": None,
        "message": fallback_note,
    }


def verify_stripe_webhook(raw_body: bytes, sig_header: str) -> bool:
    """Fail-closed Stripe-Signature (t=...,v1=...) HMAC-SHA256 verifier."""
    secret = (getattr(settings, "STRIPE_WEBHOOK_SECRET", "") or "").strip()
    if not secret or not sig_header:
        return False
    parts = {}
    for item in sig_header.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip()] = v.strip()
    ts = parts.get("t", "")
    v1 = parts.get("v1", "")
    if not ts or not v1:
        return False
    signed_payload = f"{ts}.".encode("utf-8") + (raw_body or b"")
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)


def compute_admin_mrr() -> Dict[str, Any]:
    """Aggregates live Monthly Recurring Revenue (MRR) and subscriber distribution for Admin."""
    from apps.platform_core.models import FeatureFlag, SubscriptionPlan, UserSubscription

    seed_default_plans_and_flags()
    active_subs = list(
        UserSubscription.objects.filter(status__in=["active", "trialing"]).select_related("plan")
    )
    mrr_usd = round(sum(float(s.plan.price_usd_monthly) for s in active_subs), 2)
    mrr_egp = round(sum(float(s.plan.price_egp_monthly) for s in active_subs), 2)
    paid_count = sum(1 for s in active_subs if float(s.plan.price_usd_monthly) > 0.0)

    by_plan: List[Dict[str, Any]] = []
    for p in SubscriptionPlan.objects.filter(is_active=True).order_by("sort_order"):
        cnt = sum(1 for s in active_subs if s.plan_id == p.id)
        by_plan.append({
            "slug": p.slug,
            "name_en": p.name_en,
            "billing_scope": p.billing_scope,
            "price_usd_monthly": p.price_usd_monthly,
            "active_subscribers": cnt,
            "plan_mrr_usd": round(cnt * float(p.price_usd_monthly), 2),
        })

    return {
        "mrr_usd": mrr_usd,
        "mrr_egp": mrr_egp,
        "arr_usd": round(mrr_usd * 12.0, 2),
        "active_paid_subscriptions": paid_count,
        "total_active_subscriptions": len(active_subs),
        "paywall_enforced": FeatureFlag.is_active("enforce_subscription_paywalls", default=False),
        "by_plan": by_plan,
    }
