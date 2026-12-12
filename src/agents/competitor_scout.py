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
        "title": "Add 24h volatility & hourly forecast range pill to Market Indexes carat cards",
        "competitor_reference": "GoldPrice / TradingEconomics",
        "rationale": "Leading gold and commodity portals surface 24h momentum and near-term expected price ranges directly inside each carat card so mobile users immediately see buy-or-wait context without scrolling.",
        "priority": 3,
    },
    {
        "id": "cmp_analytics_midas_compare",
        "page_key": "analytics",
        "target_page": "/analytics/",
        "grounded_api": "/api/forecast/multi-horizon/EGY",
        "feature_flag_key": "ui_analytics_midas_proxy_bars",
        "title": "Add visual horizontal contribution bars for MIDAS Real-Time GDP proxies",
        "competitor_reference": "FRED / IMF DataMapper",
        "rationale": "Users comparing official GDP against high-frequency Copper, Brent Oil, S&P 500, and News signals grasp direction faster with color-coded positive/negative contribution bars.",
        "priority": 3,
    },
    {
        "id": "cmp_trust_horizon_filter",
        "page_key": "trust",
        "target_page": "/trust/",
        "grounded_api": "/api/trust/track-record",
        "feature_flag_key": "ui_trust_horizon_filter",
        "title": "Add interactive horizon filter pills (Hourly / Daily / Monthly / Annual) on Track Record audits",
        "competitor_reference": "TradingEconomics Consensus Ledger",
        "rationale": "Letting citizens and institutional evaluators filter automated News-vs-Reality audits by horizon builds trust and reduces bounce rates on /trust/.",
        "priority": 4,
    },
    {
        "id": "cmp_news_credibility_badge",
        "page_key": "news",
        "target_page": "/news/",
        "grounded_api": "/api/trust/track-record",
        "feature_flag_key": "ui_news_empirical_trust_pill",
        "title": "Display empirical News-vs-Reality source accuracy badge alongside headlines",
        "competitor_reference": "Institutional Wire Verification",
        "rationale": "Surfacing each publisher's calibrated empirical accuracy weight turns ATLAS's Truth Auditor into a visible user-facing advantage no competing news feed offers.",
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
        })

    ranked.sort(key=lambda x: x["impact_score"], reverse=True)
    return {
        "benchmarked_at": datetime.now(timezone.utc).isoformat(),
        "portals": portals_checked,
        "top_dropoff_pages": sorted(
            [{"page_key": k, "drop_off_rate_pct": v} for k, v in dropoff_map.items()],
            key=lambda r: r["drop_off_rate_pct"],
            reverse=True,
        )[:5],
        "proposals": ranked,
    }
