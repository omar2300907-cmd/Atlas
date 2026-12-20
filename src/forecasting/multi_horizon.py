"""
ATLAS Multi-Horizon Forecaster & MIDAS Real-Time GDP Proxy Engine
==================================================================
Bridges high-frequency market & news telemetry with low-frequency official
IMF/World Bank macro panels across four forecast horizons:
  - Hourly (1h-4h):   gold_21k (or gold_spot), fx_rate, brent_oil
  - Daily  (24h):     country_risk (0-100), basket_pressure_pct
  - Monthly (30d):    realtime_gdp (MIDAS proxy nowcast), cpi_monthly
  - Annual (2027/28): gdp_annual, cpi_annual

Every forecast strictly obeys NFR-01 monotonicity (predicted_low <= predicted_mid <= predicted_high)
and stamps deduplicated, immutable rows into ForecastPredictionLog linked to triggering
NewsHeadline IDs & empirical trust-weighted news signal direction for downstream
News-vs-Reality Truth Auditing.
"""
from __future__ import annotations

import csv
import io
import math
import urllib.request
from datetime import timedelta
from typing import Any, Dict, List, Optional, Tuple

from django.utils import timezone

OIL_EXPORTER_ISOS = {"SAU", "ARE", "QAT", "KWT", "OMN", "NOR", "IRQ", "IRN", "RUS", "KAZ", "NGA", "AGO", "DZA", "LBY", "BHR", "VEN", "CAN"}

POSITIVE_ECON_WORDS = (
    "growth", "rebound", "expansion", "surplus", "investment", "deal", "recovery",
    "export", "record output", "rate cut", "upgrade", "stability", "easing", "boost",
)
NEGATIVE_ECON_WORDS = (
    "crisis", "surge", "inflation", "shortage", "war", "strike", "blockade", "tension",
    "default", "devaluation", "recession", "downgrade", "cut", "sanction", "disruption",
    "jump", "spike", "deficit", "shock", "unrest", "collapse",
)

COUNTRY_FX_SYMBOL = {
    "EGY": ("EGP=X", "USD / EGP"),
    "TUR": ("TRY=X", "USD / TRY"),
    "GBR": ("GBPUSD=X", "GBP / USD"),
    "DEU": ("EURUSD=X", "EUR / USD"),
    "FRA": ("EURUSD=X", "EUR / USD"),
    "ITA": ("EURUSD=X", "EUR / USD"),
    "ESP": ("EURUSD=X", "EUR / USD"),
    "NLD": ("EURUSD=X", "EUR / USD"),
    "USA": ("EURUSD=X", "EUR / USD (Global USD Benchmark)"),
}

# USD-pegged economies where EURUSD=X must NOT be logged as local country fx_rate
USD_PEGGED_ISOS = {"SAU", "ARE", "QAT", "BHR", "OMN", "KWT", "JOR"}


def _safe_band(low: float, mid: float, high: float) -> Tuple[float, float, float]:
    """Guarantees NFR-01: predicted_low <= predicted_mid <= predicted_high."""
    lo = min(low, mid, high)
    hi = max(low, mid, high)
    md = max(lo, min(mid, hi))
    return round(float(lo), 4), round(float(md), 4), round(float(hi), 4)


def _fetch_fred_latest_change(series_id: str = "INDPRO", timeout: float = 4.0) -> Optional[float]:
    """Optionally reads free public FRED CSV (no API key needed) and returns latest MoM % change."""
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ATLAS-MIDAS/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        rows = list(csv.reader(io.StringIO(raw)))
        vals = []
        for r in rows[1:]:
            if len(r) >= 2 and r[1] not in ("", "."):
                try:
                    vals.append(float(r[1]))
                except ValueError:
                    pass
        if len(vals) >= 2 and abs(vals[-2]) > 1e-9:
            return round(((vals[-1] - vals[-2]) / abs(vals[-2])) * 100.0, 3)
    except Exception:
        return None
    return None


def _latest_commodity(symbol: str) -> Tuple[Optional[float], float]:
    from apps.realtime.models import CommodityLivePrice
    row = CommodityLivePrice.objects.filter(symbol=symbol).order_by("-timestamp").first()
    if not row:
        return None, 0.0
    return float(row.price), float(row.change_24h_pct or 0.0)


def _compute_news_activity_signal(country_iso3: str) -> Dict[str, Any]:
    """
    Computes empirical-trust-weighted News Economic Activity score in [-1.0, +1.0]
    (positive = expansion/calming news, negative = stress/inflationary/shock news)
    plus triggering NewsHeadline IDs and directional signal ('up' | 'down' | 'neutral').
    """
    from apps.platform_core.models import NewsSourceConfig
    from apps.realtime.models import NewsHeadline
    from src.forecasting.truth_auditor import match_news_source_config

    iso = (country_iso3 or "EGY").upper()
    all_configs = list(NewsSourceConfig.objects.all())
    cutoff = timezone.now() - timedelta(days=7)
    qs = NewsHeadline.objects.filter(is_relevant=True, published_at__gte=cutoff).order_by("-published_at")
    local_rows = list(qs.filter(location__icontains=iso)[:12])
    if len(local_rows) < 3:
        local_rows.extend(list(qs[:10]))

    seen = set()
    rows = []
    for r in local_rows:
        if r.id not in seen:
            seen.add(r.id)
            rows.append(r)

    if not rows:
        return {
            "score": 0.0,
            "price_pressure_direction": "neutral",
            "gdp_direction": "neutral",
            "headline_ids": [],
            "headline_count": 0,
        }

    num = 0.0
    den = 0.0
    ids: List[int] = []
    for r in rows[:12]:
        ids.append(r.id)
        title_l = (r.title or "").lower()
        matched_cfg = match_news_source_config(r.source or "", configs=all_configs)
        w = max(0.3, min(1.8, float(matched_cfg.empirical_trust_weight or 1.0))) if matched_cfg else 1.0
        pos = sum(1 for kw in POSITIVE_ECON_WORDS if kw in title_l)
        neg = sum(1 for kw in NEGATIVE_ECON_WORDS if kw in title_l)
        tone = (pos - neg) / max(1.0, pos + neg)
        num += tone * w
        den += w

    score = max(-1.0, min(1.0, num / max(1e-6, den)))
    # Negative shock headlines push commodity/inflation prices UP and GDP DOWN
    price_dir = "up" if score <= -0.12 else ("down" if score >= 0.12 else "neutral")
    gdp_dir = "down" if score <= -0.12 else ("up" if score >= 0.12 else "neutral")
    return {
        "score": round(score, 3),
        "price_pressure_direction": price_dir,
        "gdp_direction": gdp_dir,
        "headline_ids": ids[:8],
        "headline_count": len(ids),
    }


def _baseline_macro(country_iso3: str) -> Dict[str, float]:
    from apps.warehouse.models import MacroObservation
    from src.early_warning.chronic_hardship import load_chronic_dossiers
    from src.forecasting.truth_auditor import extract_country_risk_score

    iso = (country_iso3 or "EGY").upper()
    dossiers = (load_chronic_dossiers() or {}).get("countries", {})
    dos = dossiers.get(iso) or {}
    imf = dos.get("imf_latest") or {}

    gdp = imf.get("gdp_growth_2025") or imf.get("gdp_growth_2026")
    cpi = imf.get("cpi_2025") or imf.get("cpi_2026")
    risk = extract_country_risk_score(dos)

    if gdp is None:
        ob = MacroObservation.objects.filter(country__iso3=iso, indicator__indicator_code="NY.GDP.MKTP.KD.ZG", value__isnull=False).order_by("-year").first()
        gdp = float(ob.value) if ob else 2.8
    if cpi is None:
        ob = MacroObservation.objects.filter(country__iso3=iso, indicator__indicator_code="FP.CPI.TOTL.ZG", value__isnull=False).order_by("-year").first()
        cpi = float(ob.value) if ob else 6.5
    if risk is None:
        risk = min(92.0, max(12.0, 22.0 + 0.9 * max(0.0, float(cpi))))

    return {
        "gdp_baseline": round(float(gdp), 2),
        "cpi_baseline": round(float(cpi), 2),
        "risk_baseline": round(float(risk), 2),
    }


def compute_midas_realtime_gdp(country_iso3: str = "EGY", fetch_fred: bool = False) -> Dict[str, Any]:
    """
    MIDAS (Mixed-Data Sampling) Real-Time GDP Proxy Nowcaster.
    Fuses baseline IMF/WDI annual GDP growth with high-frequency proxies:
      - Industrial Copper (HG=F) momentum (global manufacturing pulse)
      - Brent Crude Oil (BZ=F) momentum (exporter boost / importer drag)
      - S&P 500 (^GSPC) global risk-appetite momentum
      - Local FX pressure (EGP=X / TRY=X / EURUSD=X)
      - Empirical-trust-weighted News Economic Activity Index
      - Optional live FRED INDPRO MoM% (when fetch_fred=True)
    """
    iso = (country_iso3 or "EGY").upper()
    base = _baseline_macro(iso)
    gdp_base = base["gdp_baseline"]

    hg_price, hg_chg = _latest_commodity("HG=F")
    bz_price, bz_chg = _latest_commodity("BZ=F")
    sp_price, sp_chg = _latest_commodity("^GSPC")
    fx_sym, fx_label = COUNTRY_FX_SYMBOL.get(iso, ("EURUSD=X", "EUR / USD"))
    fx_price, fx_chg = _latest_commodity(fx_sym)
    news_sig = _compute_news_activity_signal(iso)
    fred_indpro = _fetch_fred_latest_change("INDPRO") if fetch_fred else None

    is_oil_exporter = iso in OIL_EXPORTER_ISOS
    # Bounded MIDAS bridge weights (percentage points of annualized GDP impact)
    copper_pp = max(-0.8, min(0.8, 0.14 * hg_chg))
    oil_pp = max(-0.7, min(0.7, (0.09 if is_oil_exporter else -0.07) * bz_chg))
    equity_pp = max(-0.5, min(0.5, 0.08 * sp_chg))
    # For USD/local pairs (EGP=X, TRY=X), rising FX = currency depreciation -> slight near-term real demand drag
    fx_drag_sign = -0.08 if fx_sym in ("EGP=X", "TRY=X") else 0.05
    fx_pp = max(-0.6, min(0.6, fx_drag_sign * fx_chg))
    news_pp = max(-0.9, min(0.9, 0.65 * news_sig["score"]))
    fred_pp = max(-0.5, min(0.5, 0.18 * fred_indpro)) if fred_indpro is not None else 0.0

    total_hf_pp = round(max(-2.5, min(2.5, copper_pp + oil_pp + equity_pp + fx_pp + news_pp + fred_pp)), 3)
    mid = round(gdp_base + total_hf_pp, 3)

    # Uncertainty half-width scales with proxy dispersion & news stress
    disp = abs(copper_pp) + abs(oil_pp) + abs(news_pp)
    half_band = round(max(0.65, min(2.8, 0.85 + 0.45 * disp)), 3)
    lo, md, hi = _safe_band(mid - half_band, mid, mid + half_band)

    proxies_used = [
        {"proxy": "Industrial Copper (HG=F)", "value": hg_price, "chg_24h_pct": round(hg_chg, 2), "gdp_impact_pp": round(copper_pp, 3)},
        {"proxy": f"Brent Crude Oil (BZ=F) [{'Exporter' if is_oil_exporter else 'Importer'}]", "value": bz_price, "chg_24h_pct": round(bz_chg, 2), "gdp_impact_pp": round(oil_pp, 3)},
        {"proxy": "Global Equities (S&P 500)", "value": sp_price, "chg_24h_pct": round(sp_chg, 2), "gdp_impact_pp": round(equity_pp, 3)},
        {"proxy": f"FX Pressure ({fx_label})", "value": fx_price, "chg_24h_pct": round(fx_chg, 2), "gdp_impact_pp": round(fx_pp, 3)},
        {"proxy": "News Economic Activity Index", "value": news_sig["score"], "chg_24h_pct": None, "gdp_impact_pp": round(news_pp, 3)},
    ]
    if fred_indpro is not None:
        proxies_used.append({"proxy": "FRED US Industrial Production (INDPRO MoM%)", "value": fred_indpro, "chg_24h_pct": fred_indpro, "gdp_impact_pp": round(fred_pp, 3)})

    return {
        "country_iso3": iso,
        "realtime_gdp_mid": md,
        "low_90": lo,
        "high_90": hi,
        "baseline_gdp": gdp_base,
        "hf_adjustment_pp": total_hf_pp,
        "proxies_used": proxies_used,
        "news_activity_score": news_sig["score"],
        "news_signal_direction": news_sig["gdp_direction"],
        "triggering_news_ids": news_sig["headline_ids"],
        "model_version": "atlas-midas-v1",
        "updated_at": timezone.now().isoformat(),
    }


def _persist_forecast_row(
    *,
    horizon: str,
    country_iso3: str,
    target_metric: str,
    low: float,
    mid: float,
    high: float,
    baseline: Optional[float],
    due_at,
    news_ids: List[int],
    news_dir: str,
    model_version: str,
    notes: str = "",
) -> int:
    from apps.platform_core.models import ForecastPredictionLog

    now = timezone.now()
    dedup_window = timedelta(minutes=50) if horizon == "hourly" else timedelta(hours=18)
    recent = ForecastPredictionLog.objects.filter(
        horizon=horizon,
        country_iso3=country_iso3,
        target_metric=target_metric,
        predicted_at__gte=now - dedup_window,
    ).first()
    if recent:
        return recent.id

    lo, md, hi = _safe_band(low, mid, high)
    row = ForecastPredictionLog.objects.create(
        horizon=horizon,
        country_iso3=country_iso3,
        target_metric=target_metric,
        predicted_low=lo,
        predicted_mid=md,
        predicted_high=hi,
        baseline_value=baseline,
        target_due_at=due_at,
        triggering_news_ids=news_ids[:8],
        news_signal_direction=news_dir,
        model_version=model_version,
        notes=notes[:500],
    )
    return row.id


def generate_multi_horizon_forecasts(
    country_iso3: str = "EGY",
    persist: bool = True,
    fetch_fred: bool = False,
) -> Dict[str, Any]:
    """
    Generates synchronized Hourly, Daily, Monthly (+ MIDAS Real-Time GDP), and Annual
    forecasts for any ATLAS economy, stamping deduplicated rows into ForecastPredictionLog.
    """
    from src.forecasting.truth_auditor import get_learned_band_multiplier

    iso = (country_iso3 or "EGY").upper()
    now = timezone.now()
    base = _baseline_macro(iso)
    news_sig = _compute_news_activity_signal(iso)
    midas = compute_midas_realtime_gdp(iso, fetch_fred=fetch_fred)

    gc_price, gc_chg = _latest_commodity("GC=F")
    bz_price, bz_chg = _latest_commodity("BZ=F")
    has_floating_fx = iso in COUNTRY_FX_SYMBOL and iso not in USD_PEGGED_ISOS
    fx_sym, fx_label = COUNTRY_FX_SYMBOL.get(iso, ("EGP=X" if iso == "EGY" else "EURUSD=X", "EUR / USD"))
    fx_price, fx_chg = _latest_commodity(fx_sym)

    gc_base = gc_price or 3050.0
    bz_base = bz_price or 82.0
    fx_base = fx_price or (50.9 if iso == "EGY" else 1.08)

    # Local 21K gold per gram for EGY (spot_oz / 31.1035 * 21/24 * USD/EGP) or Spot Gold USD globally
    if iso == "EGY":
        gold_metric = "gold_21k"
        gold_unit = "EGP/g"
        gold_base = round((gc_base / 31.1035) * (21.0 / 24.0) * fx_base, 2)
    else:
        gold_metric = "gold_spot"
        gold_unit = "USD/oz"
        gold_base = round(gc_base, 2)

    news_tilt = -news_sig["score"]  # + when stress news rises (pushes gold/oil/FX stress up)

    # 1. HOURLY (target +2h) — closed-loop band widths calibrated from Truth Auditor lessons
    gold_mult = get_learned_band_multiplier(iso, gold_metric, "hourly", mark_applied=persist)
    gold_mid = gold_base * (1.0 + 0.0012 * (gc_chg / 2.0 + news_tilt))
    gold_hw = max(gold_base * 0.006, gold_base * (0.004 + 0.002 * abs(gc_chg))) * gold_mult
    g_lo, g_md, g_hi = _safe_band(gold_mid - gold_hw, gold_mid, gold_mid + gold_hw)

    oil_mult = get_learned_band_multiplier(iso, "brent_oil", "hourly", mark_applied=persist)
    oil_mid = bz_base * (1.0 + 0.0025 * (bz_chg / 2.0 + news_tilt))
    oil_hw = max(0.75, bz_base * (0.012 + 0.003 * abs(bz_chg))) * oil_mult
    o_lo, o_md, o_hi = _safe_band(oil_mid - oil_hw, oil_mid, oil_mid + oil_hw)

    hourly = [
        {
            "horizon": "hourly",
            "target_metric": gold_metric,
            "label": "Local 21K Gold (EGP/g)" if iso == "EGY" else "Global Spot Gold (USD/oz)",
            "unit": gold_unit,
            "baseline_value": gold_base,
            "predicted_low": g_lo,
            "predicted_mid": g_md,
            "predicted_high": g_hi,
            "target_due_at": (now + timedelta(hours=2)).isoformat(),
            "news_signal_direction": news_sig["price_pressure_direction"],
            "model_version": "atlas-mh-hourly-v1",
        },
    ]
    if has_floating_fx:
        fx_mult = get_learned_band_multiplier(iso, "fx_rate", "hourly", mark_applied=persist)
        fx_mid = fx_base * (1.0 + 0.0008 * (fx_chg / 2.0 + 0.5 * news_tilt))
        fx_hw = max(fx_base * 0.004, fx_base * (0.003 + 0.0015 * abs(fx_chg))) * fx_mult
        f_lo, f_md, f_hi = _safe_band(fx_mid - fx_hw, fx_mid, fx_mid + fx_hw)
        hourly.append({
            "horizon": "hourly",
            "target_metric": "fx_rate",
            "label": f"FX Rate ({fx_label})",
            "unit": fx_sym,
            "baseline_value": round(fx_base, 4),
            "predicted_low": f_lo,
            "predicted_mid": f_md,
            "predicted_high": f_hi,
            "target_due_at": (now + timedelta(hours=2)).isoformat(),
            "news_signal_direction": news_sig["price_pressure_direction"],
            "model_version": "atlas-mh-hourly-v1",
        })
    hourly.append({
        "horizon": "hourly",
        "target_metric": "brent_oil",
        "label": "Brent Crude Oil (USD/bbl)",
        "unit": "USD/bbl",
        "baseline_value": round(bz_base, 2),
        "predicted_low": o_lo,
        "predicted_mid": o_md,
        "predicted_high": o_hi,
        "target_due_at": (now + timedelta(hours=2)).isoformat(),
        "news_signal_direction": news_sig["price_pressure_direction"],
        "model_version": "atlas-mh-hourly-v1",
    })

    # 2. DAILY (target +24h)
    risk_mult = get_learned_band_multiplier(iso, "country_risk", "daily", mark_applied=persist)
    risk_base = base["risk_baseline"]
    risk_mid = max(5.0, min(98.0, risk_base + 2.4 * news_tilt + 0.35 * max(0.0, bz_chg)))
    risk_hw = 4.5 * risk_mult
    r_lo, r_md, r_hi = _safe_band(max(0.0, risk_mid - risk_hw), risk_mid, min(100.0, risk_mid + risk_hw))

    basket_base = round(base["cpi_baseline"] / 12.0, 2)
    basket_mid = basket_base + 0.25 * news_tilt + 0.08 * max(-2.0, min(3.0, bz_chg))
    b_lo, b_md, b_hi = _safe_band(basket_mid - 0.65, basket_mid, basket_mid + 0.65)

    daily = [
        {
            "horizon": "daily",
            "target_metric": "country_risk",
            "label": "Daily Economic Stress Index (0-100)",
            "unit": "pts",
            "baseline_value": risk_base,
            "predicted_low": r_lo,
            "predicted_mid": r_md,
            "predicted_high": r_hi,
            "target_due_at": (now + timedelta(hours=24)).isoformat(),
            "news_signal_direction": news_sig["price_pressure_direction"],
            "model_version": "atlas-mh-daily-v1",
        },
        {
            "horizon": "daily",
            "target_metric": "basket_pressure_pct",
            "label": "Household Basket Monthly Pulse (%)",
            "unit": "%",
            "baseline_value": basket_base,
            "predicted_low": b_lo,
            "predicted_mid": b_md,
            "predicted_high": b_hi,
            "target_due_at": (now + timedelta(hours=24)).isoformat(),
            "news_signal_direction": news_sig["price_pressure_direction"],
            "model_version": "atlas-mh-daily-v1",
        },
    ]

    # 3. MONTHLY (target +30d): MIDAS Real-Time GDP Proxy + Monthly Annualized CPI Nowcast
    cpi_mult = get_learned_band_multiplier(iso, "cpi_monthly", "monthly", mark_applied=persist)
    cpi_mid = base["cpi_baseline"] + 0.9 * news_tilt + 0.15 * max(-3.0, min(5.0, bz_chg))
    cpi_hw = max(1.2, abs(cpi_mid) * 0.14) * cpi_mult
    c_lo, c_md, c_hi = _safe_band(cpi_mid - cpi_hw, cpi_mid, cpi_mid + cpi_hw)

    monthly = [
        {
            "horizon": "monthly",
            "target_metric": "realtime_gdp",
            "label": "MIDAS Real-Time GDP Proxy Growth (%)",
            "unit": "%",
            "baseline_value": midas["baseline_gdp"],
            "predicted_low": midas["low_90"],
            "predicted_mid": midas["realtime_gdp_mid"],
            "predicted_high": midas["high_90"],
            "target_due_at": (now + timedelta(days=30)).isoformat(),
            "news_signal_direction": midas["news_signal_direction"],
            "model_version": midas["model_version"],
        },
        {
            "horizon": "monthly",
            "target_metric": "cpi_monthly",
            "label": "Monthly Annualized CPI Nowcast (%)",
            "unit": "%",
            "baseline_value": base["cpi_baseline"],
            "predicted_low": c_lo,
            "predicted_mid": c_md,
            "predicted_high": c_hi,
            "target_due_at": (now + timedelta(days=30)).isoformat(),
            "news_signal_direction": news_sig["price_pressure_direction"],
            "model_version": "atlas-mh-monthly-v1",
        },
    ]

    # 4. ANNUAL (target +365d)
    ann_gdp_mid = round(0.65 * base["gdp_baseline"] + 0.35 * midas["realtime_gdp_mid"], 2)
    ag_lo, ag_md, ag_hi = _safe_band(ann_gdp_mid - 1.6, ann_gdp_mid, ann_gdp_mid + 1.6)
    ann_cpi_mid = round(0.75 * base["cpi_baseline"] + 0.25 * c_md, 2)
    ac_lo, ac_md, ac_hi = _safe_band(max(0.0, ann_cpi_mid - max(1.8, ann_cpi_mid * 0.18)), ann_cpi_mid, ann_cpi_mid + max(1.8, ann_cpi_mid * 0.18))

    annual = [
        {
            "horizon": "annual",
            "target_metric": "gdp_annual",
            "label": "Next-Year Real GDP Growth Forecast (%)",
            "unit": "%",
            "baseline_value": base["gdp_baseline"],
            "predicted_low": ag_lo,
            "predicted_mid": ag_md,
            "predicted_high": ag_hi,
            "target_due_at": (now + timedelta(days=365)).isoformat(),
            "news_signal_direction": midas["news_signal_direction"],
            "model_version": "atlas-mh-annual-v1",
        },
        {
            "horizon": "annual",
            "target_metric": "cpi_annual",
            "label": "Next-Year Annual CPI Inflation Forecast (%)",
            "unit": "%",
            "baseline_value": base["cpi_baseline"],
            "predicted_low": ac_lo,
            "predicted_mid": ac_md,
            "predicted_high": ac_hi,
            "target_due_at": (now + timedelta(days=365)).isoformat(),
            "news_signal_direction": news_sig["price_pressure_direction"],
            "model_version": "atlas-mh-annual-v1",
        },
    ]

    persisted_ids: List[int] = []
    if persist:
        for group, delta in (
            (hourly, timedelta(hours=2)),
            (daily, timedelta(hours=24)),
            (monthly, timedelta(days=30)),
            (annual, timedelta(days=365)),
        ):
            for item in group:
                pid = _persist_forecast_row(
                    horizon=item["horizon"],
                    country_iso3=iso,
                    target_metric=item["target_metric"],
                    low=item["predicted_low"],
                    mid=item["predicted_mid"],
                    high=item["predicted_high"],
                    baseline=item["baseline_value"],
                    due_at=now + delta,
                    news_ids=news_sig["headline_ids"],
                    news_dir=item["news_signal_direction"],
                    model_version=item["model_version"],
                    notes=f"Auto-stamped by Multi-Horizon Forecaster ({item['label']}).",
                )
                item["log_id"] = pid
                persisted_ids.append(pid)

    return {
        "country_iso3": iso,
        "generated_at": now.isoformat(),
        "midas_realtime_gdp": midas,
        "news_activity": news_sig,
        "hourly": hourly,
        "daily": daily,
        "monthly": monthly,
        "annual": annual,
        "persisted_log_ids": persisted_ids,
    }
