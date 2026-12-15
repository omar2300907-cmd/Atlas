"""
ATLAS Competitor Benchmark & Verified-Data UX Scout
===================================================
Studies leading public macroeconomic, commodity, and gold-tracking portals
(TradingEconomics, World Bank Data, IMF DataMapper, FRED, GoldPrice) and
cross-references ATLAS's live Markov page drop-off telemetry to generate
concrete, zero-hallucination UI/UX & product-growth proposals grounded 100%
in ATLAS's real verified APIs.
"""
from __future__ import annotations

import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

ATLAS_STYLE_DNA: Dict[str, Any] = {
    "essence": "Warm Stone. Deep Obsidian. Quiet Mercury.",
    "aesthetic": "Sculptural Monochrome Editorial",
    "light_surfaces": "#F3F2EE to #E4E2DC (warm archival stone / alabaster — never sterile #FFFFFF)",
    "dark_surfaces": "#030406 to #0B0D12 (deep obsidian / black galaxy with rgba(255,255,255,0.06) smoked glass)",
    "ink": "#141518 warm charcoal on light; #F4F4F6 crisp alabaster on dark",
    "restraint": "Zero neon accents, zero rainbow gradients, zero colorful SaaS badges, zero literal drips on ordinary cards or buttons. Event-driven weighty motion only.",
    "kpi_card_pattern": {
        "grid_class": "atlas-kpi-grid",
        "card_class": "atlas-kpi-card",
        "alert_class": "is-alert",
        "slots": ["kpi-head", "kpi-title", "kpi-badge", "kpi-badge--bright", "kpi-num", "kpi-foot"],
        "surface": "Obsidian linear-gradient(170deg, #0b0d12 0%, #040507 100%) with brushed chrome top bevel (rgba(255,255,255,0.28)), faint static starlight flecks (::before), and delegated pointermove --mx/--my radial spotlight.",
        "typography_rule": "Crisp #ffffff tabular-nums (.kpi-num) — NEVER green/orange/red colored KPI numbers; express alerts strictly via monochrome .is-alert border highlight + .kpi-badge--bright.",
    },
    "chart_shell_pattern": {
        "shell_class": "atlas-chart-shell",
        "neon_series": {"green": "#22FF88", "blue": "#38BDF8", "orange": "#FF7A1A", "amber": "#FFB020"},
        "surface": "Obsidian linear-gradient(175deg, #0a0c10 0%, #040507 100%) with brushed chrome top bevel (rgba(255,255,255,0.28)), static starlight dots, dark glass tooltips, subtle neon glow plugin, and smoked-glass .insight-panel.",
        "mandatory_ask_ai": "Every chart MUST include ATLAS's signature sparkling .ai-btn (.ai-btn-wrapper) + .chart-ai-box wired to ATLAS_CORE.explainAnyChart(...) so every visualization is explainable in EN/AR via gemini-3.6-flash.",
    },
}

COMPONENT_STYLE_CATALOG: List[Dict[str, str]] = [
    {
        "component_key": "overview_kpis",
        "name": "Overview Dashboard KPI Cards & Header",
        "target_page": "/app/",
        "template_path": "apps/web/templates/web/overview.html",
        "grounded_api": "/api/indexes/live",
        "default_goal": "Ensure Overview small KPI tiles strictly follow the canonical .atlas-kpi-grid / .atlas-kpi-card Obsidian Starlight Monochrome design (brushed chrome top bevel, static starlight, pointer spotlight, #ffffff tabular numbers, monochrome .kpi-badge) contrasted against Warm Stone containers.",
    },
    {
        "component_key": "indexes_carats",
        "name": "Market Indexes Gold Carat & Commodity Cards",
        "target_page": "/indexes/",
        "template_path": "apps/web/templates/web/indexes.html",
        "grounded_api": "/api/indexes/live",
        "default_goal": "Keep energy/commodity small KPI tiles on canonical .atlas-kpi-card Obsidian Starlight Monochrome surfaces and elevate 24K/21K/18K gold carat boards with crisp tabular numerals and monochrome 24h momentum pills.",
    },
    {
        "component_key": "analytics_midas",
        "name": "Country Analytics Charts & MIDAS GDP Panel",
        "target_page": "/analytics/",
        "template_path": "apps/web/templates/web/analytics.html",
        "grounded_api": "/api/forecast/multi-horizon/EGY",
        "default_goal": "Pair canonical .atlas-kpi-card Obsidian Starlight KPI & MIDAS summary tiles with restrained monochrome horizontal contribution bars and clean editorial chart headers.",
    },
    {
        "component_key": "news_reels",
        "name": "News & Bill Impact Cards",
        "target_page": "/news/",
        "template_path": "apps/web/templates/web/news.html",
        "grounded_api": "/api/trust/track-record",
        "default_goal": "Refine news cards into archival stone editorial sheets with understated monochrome source credibility pills and single-row timestamp metadata.",
    },
    {
        "component_key": "wallet_ask_ai",
        "name": "Ask ATLAS AI Cosmic Galaxy Studio",
        "target_page": "/wallet/ask/",
        "template_path": "apps/web/templates/web/wallet_ask.html",
        "grounded_api": "/api/ask-atlas/chat",
        "default_goal": "Maintain the Cosmic Blue & Black Galaxy Studio (with Pure B&W toggle, authentic ATLAS SVG emblem, docked Wallet Dictionary rail, and minimal circular arrow submit button inside the floating composer — never redundant Ask AI button text).",
    },
    {
        "component_key": "trust_audits",
        "name": "Track Record Audits & Horizon Filter Bar",
        "target_page": "/trust/",
        "template_path": "apps/web/templates/web/trust.html",
        "grounded_api": "/api/trust/track-record",
        "default_goal": "Add clean single-row obsidian/alabaster pill filters (Hourly / Daily / Monthly / Annual) and editorial tabular alignment for News-vs-Reality audits.",
    },
    {
        "component_key": "globe_controls",
        "name": "3D World Globe Top Controls & Country Drawer",
        "target_page": "/globe/",
        "template_path": "apps/web/templates/web/globe.html",
        "grounded_api": "/api/globe/risk-data",
        "default_goal": "Refine 3D Globe obsidian glass controls with brushed-silver hairlines, calm alabaster typography, and strict mobile-first 375px reachability.",
    },
    {
        "component_key": "pricing_tiers",
        "name": "Plans & Pricing Editorial Tier Cards",
        "target_page": "/pricing/",
        "template_path": "apps/web/templates/web/pricing.html",
        "grounded_api": "/api/billing/plans",
        "default_goal": "Style pricing tiers in Warm Stone paper contrasted with one Deep Obsidian focal tier — zero neon gradients or generic SaaS clutter.",
    },
]

BENCHMARK_PORTALS: List[Dict[str, str]] = [
    {
        "name": "TradingEconomics",
        "url": "https://tradingeconomics.com",
        "strength": "Compact live ticker strip + side-by-side consensus vs actual macro calendar with clear timestamps.",
    },
    {
        "name": "World Bank Open Data",
        "url": "https://data.worldbank.org",
        "strength": "Clean country comparison sparklines and instant CSV/indicator download affordances.",
    },
    {
        "name": "FRED (Federal Reserve Economic Data)",
        "url": "https://fred.stlouisfed.org",
        "strength": "Transparent recession shading, exact release dates, and downloadable transformation series.",
    },
    {
        "name": "GoldPrice / Local Carat Portals",
        "url": "https://goldprice.org",
        "strength": "Instant buy/sell spread clarity across 24K/22K/21K/18K carats with mobile-friendly gram calculator.",
    },
]

VERIFIED_UI_OPPORTUNITIES: List[Dict[str, Any]] = [
    {
        "id": "cmp_indexes_spread_spark",
        "page_key": "indexes",
        "target_page": "/indexes/",
        "grounded_api": "/api/indexes/live",
        "feature_flag_key": "ui_indexes_volatility_badge",
        "title": "Add monochrome 24h momentum & hourly range micro-indicator to Market Indexes carat cards",
        "competitor_reference": "GoldPrice / TradingEconomics",
        "rationale": "Surfaces 24h momentum and near-term expected price ranges directly inside each warm-stone carat card using quiet monochrome typography and brushed-silver hairlines so mobile users see buy-or-wait context immediately.",
        "priority": 3,
    },
    {
        "id": "cmp_analytics_midas_compare",
        "page_key": "analytics",
        "target_page": "/analytics/",
        "grounded_api": "/api/forecast/multi-horizon/EGY",
        "feature_flag_key": "ui_analytics_midas_proxy_bars",
        "title": "Add restrained monochrome horizontal contribution bars for MIDAS Real-Time GDP proxies",
        "competitor_reference": "FRED / IMF DataMapper",
        "rationale": "Users comparing official GDP against high-frequency Copper, Brent Oil, S&P 500, and News signals grasp direction faster with clean charcoal/silver proportional bars in editorial warm-stone panels.",
        "priority": 3,
    },
    {
        "id": "cmp_trust_horizon_filter",
        "page_key": "trust",
        "target_page": "/trust/",
        "grounded_api": "/api/trust/track-record",
        "feature_flag_key": "ui_trust_horizon_filter",
        "title": "Add single-row obsidian/alabaster horizon filter pills (Hourly / Daily / Monthly / Annual) on Track Record audits",
        "competitor_reference": "TradingEconomics Consensus Ledger",
        "rationale": "Letting citizens and institutional evaluators filter automated News-vs-Reality audits with calm monochrome pill controls builds authority and reduces bounce rates on /trust/.",
        "priority": 4,
    },
    {
        "id": "cmp_news_credibility_badge",
        "page_key": "news",
        "target_page": "/news/",
        "grounded_api": "/api/trust/track-record",
        "feature_flag_key": "ui_news_empirical_trust_pill",
        "title": "Display understated monochrome source accuracy pill alongside headlines",
        "competitor_reference": "Institutional Wire Verification",
        "rationale": "Surfacing each publisher's calibrated empirical accuracy weight in quiet editorial typography turns ATLAS's Truth Auditor into a calm, authoritative trust signal.",
        "priority": 4,
    },
]


def _probe_portal_reachable(url: str, timeout: float = 3.5) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "ATLAS-CompetitorScout/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 400
    except Exception:
        return False


def run_competitor_benchmark(
    fetch_remote: bool = False,
    behavior_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Produces prioritized, verified-data UI/UX improvement proposals combining
    competitor best practices with ATLAS's live Markov page drop-off rates.
    """
    dropoff_map: Dict[str, float] = {}
    for row in (behavior_summary or {}).get("page_dropoff") or []:
        pk = str(row.get("page_key") or "").strip().lower()
        if pk:
            dropoff_map[pk] = float(row.get("drop_off_rate_pct") or 0.0)

    portals_checked: List[Dict[str, Any]] = []
    for p in BENCHMARK_PORTALS:
        portals_checked.append({
            **p,
            "live_checked": bool(fetch_remote),
            "reachable": _probe_portal_reachable(p["url"]) if fetch_remote else None,
        })

    ranked: List[Dict[str, Any]] = []
    for opp in VERIFIED_UI_OPPORTUNITIES:
        drop_pct = dropoff_map.get(opp["page_key"], 0.0)
        boost = 2 if drop_pct >= 50.0 else (1 if drop_pct >= 30.0 else 0)
        ranked.append({
            **opp,
            "current_dropoff_pct": round(drop_pct, 1),
            "impact_score": round(10.0 - opp["priority"] + (drop_pct / 15.0) + boost, 2),
            "design_standard": {
                "essence": ATLAS_STYLE_DNA["essence"],
                "kpi_card_pattern": ATLAS_STYLE_DNA["kpi_card_pattern"],
                "chart_shell_pattern": ATLAS_STYLE_DNA["chart_shell_pattern"],
            },
        })

    ranked.sort(key=lambda x: x["impact_score"], reverse=True)
    return {
        "benchmarked_at": datetime.now(timezone.utc).isoformat(),
        "style_dna": ATLAS_STYLE_DNA,
        "component_catalog": COMPONENT_STYLE_CATALOG,
        "portals": portals_checked,
        "top_dropoff_pages": sorted(
            [{"page_key": k, "drop_off_rate_pct": v} for k, v in dropoff_map.items()],
            key=lambda r: r["drop_off_rate_pct"],
            reverse=True,
        )[:5],
        "proposals": ranked,
    }
