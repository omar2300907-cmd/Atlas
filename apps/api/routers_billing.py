"""
ATLAS SaaS Billing & Subscription API Router
============================================
Exposes public plans catalog, authenticated subscription status & Stripe/sandbox checkout,
idempotent HMAC-verified Stripe webhooks, and Admin-only MRR analytics.
"""
from __future__ import annotations

import json
from typing import Optional

from django.contrib.auth import get_user_model
from django.db import transaction
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.platform_core.auth import get_authenticated_user, require_roles
from apps.platform_core.billing import (
    compute_admin_mrr,
    create_checkout_session,
    ensure_plans_seeded_readonly_safe,
    get_effective_subscription,
    verify_stripe_webhook,
)
from apps.platform_core.models import FeatureFlag, Organization, SubscriptionPlan, UserSubscription

User = get_user_model()
billing_router = Router(tags=["Subscriptions & Billing"])


class CheckoutIn(Schema):
    plan_slug: str
    organization_id: Optional[int] = None
    success_url: str = ""
    cancel_url: str = ""


@billing_router.get("/billing/plans")
def list_billing_plans(request):
    """Public endpoint returning all active ATLAS subscription plans (read-only safe)."""
    ensure_plans_seeded_readonly_safe()
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by("sort_order")
    return {
        "paywall_enforced": FeatureFlag.is_active("enforce_subscription_paywalls", default=False),
        "plans": [
            {
                "slug": p.slug,
                "name_en": p.name_en,
                "name_ar": p.name_ar,
                "tagline_en": p.tagline_en,
                "tagline_ar": p.tagline_ar,
                "price_usd_monthly": p.price_usd_monthly,
                "price_egp_monthly": p.price_egp_monthly,
                "billing_scope": p.billing_scope,
                "ask_ai_daily_limit": p.ask_ai_daily_limit,
                "features": p.features_json,
            }
            for p in plans
        ],
    }


@billing_router.get("/billing/my-subscription")
def my_subscription(request):
    """Returns effective subscription (including inherited Organization university_campus coverage)."""
    user = get_authenticated_user(request)
    if not user:
        raise HttpError(401, "Sign in to view your subscription plan.")
    return get_effective_subscription(user)


@billing_router.post("/billing/checkout")
def billing_checkout(request, payload: CheckoutIn):
    """Creates a Stripe Checkout Session or activates a graduation-mode sandbox preview."""
    user = get_authenticated_user(request)
    if not user:
        raise HttpError(401, "Sign in to upgrade or preview a subscription plan.")
    try:
        return create_checkout_session(
            user=user,
            plan_slug=payload.plan_slug,
            organization_id=payload.organization_id,
            success_url=payload.success_url,
            cancel_url=payload.cancel_url,
        )
    except PermissionError as exc:
        raise HttpError(403, str(exc))
    except ValueError as exc:
        raise HttpError(400, str(exc))
    except Exception as exc:
        raise HttpError(502, f"Payment provider error: {exc}")


@billing_router.post("/billing/webhook")
def stripe_webhook(request):
    """Idempotent, fail-closed Stripe webhook handler (HMAC-SHA256 verified with replay window)."""
    raw = request.body or b""
    sig = request.headers.get("Stripe-Signature") or request.META.get("HTTP_STRIPE_SIGNATURE", "")
    if not verify_stripe_webhook(raw, sig):
        raise HttpError(403, "Invalid or unconfigured Stripe webhook signature.")

    try:
        event = json.loads(raw.decode("utf-8"))
    except Exception:
        raise HttpError(400, "Invalid JSON webhook payload.")

    ev_type = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}

    if ev_type == "checkout.session.completed":
        plan = SubscriptionPlan.objects.filter(slug=meta.get("plan_slug", "")).first()
        if plan:
            org_id = meta.get("organization_id")
            uid = meta.get("user_id")
            stripe_sub_id = str(obj.get("subscription") or obj.get("id") or "").strip()
            stripe_cust_id = str(obj.get("customer") or "").strip()
            with transaction.atomic():
                if plan.billing_scope == "organization" and str(org_id or "").isdigit():
                    org = Organization.objects.filter(id=int(org_id)).first()
                    if org:
                        UserSubscription.objects.filter(
                            organization=org, status__in=["active", "trialing"]
                        ).exclude(stripe_subscription_id=stripe_sub_id).update(status="canceled")
                        if stripe_sub_id:
                            UserSubscription.objects.update_or_create(
                                stripe_subscription_id=stripe_sub_id,
                                defaults={
                                    "organization": org,
                                    "user": None,
                                    "plan": plan,
                                    "status": "active",
                                    "stripe_customer_id": stripe_cust_id,
                                },
                            )
                elif str(uid or "").isdigit():
                    u = User.objects.filter(id=int(uid)).first()
                    if u:
                        UserSubscription.objects.filter(
                            user=u, status__in=["active", "trialing"]
                        ).exclude(stripe_subscription_id=stripe_sub_id).update(status="canceled")
                        if stripe_sub_id:
                            UserSubscription.objects.update_or_create(
                                stripe_subscription_id=stripe_sub_id,
                                defaults={
                                    "user": u,
                                    "organization": None,
                                    "plan": plan,
                                    "status": "active",
                                    "stripe_customer_id": stripe_cust_id,
                                },
                            )
    elif ev_type == "customer.subscription.deleted":
        sub_id = str(obj.get("id") or "").strip()
        if sub_id:
            UserSubscription.objects.filter(stripe_subscription_id=sub_id).update(status="canceled")

    return {"received": True, "event_type": ev_type}


@billing_router.get("/admin/billing/mrr")
def admin_billing_mrr(request):
    """Admin-only SaaS Monthly Recurring Revenue (MRR) & subscriber telemetry."""
    require_roles(request, ["admin"])
    return compute_admin_mrr()
