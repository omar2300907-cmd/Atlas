"""
ATLAS Closed-Loop News-vs-Reality Truth Auditor
================================================
Audits every matured ForecastPredictionLog against real observed market prices
and official macro actuals, computes band hit rate, directional accuracy, and
News-vs-Reality truth match rate, calibrates NewsSourceConfig.empirical_trust_weight
strictly bounded inside [0.3, 1.8], and feeds verified misses back into:
  1. Living Hybrid RAG (`RAGKnowledgeDocument`, doc_type='track_record_lesson')
  2. Agent Self-Learning Memory (`AgentLearningMemory`, lesson_type='forecasting_rule')

Missing or unobservable actuals are skipped cleanly (verified_at stays None) with zero crash.
"""
from __future__ import annotations

from datetime import timedelta
import re
from typing import Any, Dict, List, Optional

from django.db.models import F
from django.utils import timezone

from src.forecasting.multi_horizon import COUNTRY_FX_SYMBOL, USD_PEGGED_ISOS

MIN_TRUST_WEIGHT = 0.3
MAX_TRUST_WEIGHT = 1.8
MIN_BAND_MULTIPLIER = 0.90
MAX_BAND_MULTIPLIER = 1.85
GLOBAL_COMMODITY_METRICS = {
    "brent_oil",
    "gold_spot",
    "wti_oil",
    "natural_gas",
    "silver_spot",
    "wheat",
    "copper",
}
_PUBLISHER_BRAND_STEMS = (
    ("al jazeera", ("al jazeera", "aljazeera")),
    ("bbc", ("bbc",)),
    ("cnbc", ("cnbc",)),
    ("reuters", ("reuters",)),
    ("ahram", ("ahram",)),
    ("imf", ("imf", "international monetary fund")),
    ("fao", ("fao", "food and agriculture")),
    ("reliefweb", ("reliefweb",)),
    ("unicef", ("unicef",)),
    ("shipping", ("shipping wire", "regional shipping")),
    ("rumor", ("community rumor", "rumor")),
)
_BAND_MULT_RE = re.compile(r"band_mult=([0-9]+(?:\.[0-9]+)?)x")


def _normalize_source_label(raw: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (raw or "").lower()).split())


def match_news_source_config(src_name: str, configs: Optional[List[Any]] = None):
    """
    Matches a NewsHeadline publisher name (e.g. 'BBC World', 'Al Jazeera') to its
    corresponding NewsSourceConfig row (e.g. 'BBC Business & Middle East', 'Al Jazeera Economy').
    Exact case-insensitive match takes precedence, followed by publisher brand matching.
    """
    from apps.platform_core.models import NewsSourceConfig

    raw = (src_name or "").strip()
    if not raw:
        return None
    rows = list(configs) if configs is not None else list(NewsSourceConfig.objects.all())
    if not rows:
        return None

    low = raw.lower()
    for cfg in rows:
        if (cfg.name or "").strip().lower() == low:
            return cfg

    norm_src = _normalize_source_label(raw)
    if not norm_src:
        return None

    norm_cfgs = [(cfg, _normalize_source_label(cfg.name or "")) for cfg in rows]
    for _, aliases in _PUBLISHER_BRAND_STEMS:
        if any(a in norm_src for a in aliases):
            brand_hits = [cfg for cfg, nc in norm_cfgs if any(a in nc for a in aliases)]
            if len(brand_hits) == 1:
                return brand_hits[0]
            if brand_hits:
                active_hits = [c for c in brand_hits if getattr(c, "is_active", False)]
                return active_hits[0] if active_hits else brand_hits[0]

    # Unambiguous leading-brand containment fallback (e.g. "Bloomberg Markets" -> "Bloomberg")
    first_tok = norm_src.split()[0]
    if len(first_tok) >= 4:
        tok_hits = [cfg for cfg, nc in norm_cfgs if nc.startswith(first_tok) or f" {first_tok} " in f" {nc} "]
        if len(tok_hits) == 1:
            return tok_hits[0]

    return None


def extract_country_risk_score(dos: Optional[Dict[str, Any]]) -> Optional[float]:
    """Reads the canonical 0-100 country hardship/risk score from a chronic dossier."""
    if not isinstance(dos, dict):
        return None
    for key in ("chronic_hardship_pct", "effective_realtime_risk_pct", "chronic_hardship_score", "composite_risk_score"):
        val = dos.get(key)
        if val is not None:
            try:
                return float(val)
            except (TypeError, ValueError):
                continue
    return None


def canonical_forecast_scope_key(country_iso3: str, target_metric: str, horizon: str) -> str:
    """Groups global commodity metrics under global:<metric>:<horizon> to avoid 5x duplicate rules."""
    metric = (target_metric or "").strip().lower()
    horiz = (horizon or "hourly").strip().lower()
    if metric in GLOBAL_COMMODITY_METRICS:
        return f"global:{metric}:{horiz}"
    iso = (country_iso3 or "EGY").strip().upper()
    return f"{iso}:{metric}:{horiz}"


def get_learned_band_multiplier(
    country_iso3: str,
    target_metric: str,
    horizon: str,
    mark_applied: bool = False,
) -> float:
    """
    Returns the Truth-Auditor-calibrated 90% band-width multiplier in [0.90, 1.85]
    for (country_iso3, target_metric, horizon), optionally incrementing times_applied.
    """
    from apps.platform_core.models import AgentLearningMemory

    scope_key = canonical_forecast_scope_key(country_iso3, target_metric, horizon)
    rule = (
        AgentLearningMemory.objects.filter(
            is_active=True,
            lesson_type="forecasting_rule",
            scope_key=scope_key,
        )
        .order_by("-updated_at", "-id")
        .first()
    )
    if not rule:
        return 1.0
    m = _BAND_MULT_RE.search(rule.lesson_text or "")
    if not m:
        return 1.0
    try:
        mult = float(m.group(1))
    except (TypeError, ValueError):
        return 1.0
    bounded = round(max(MIN_BAND_MULTIPLIER, min(MAX_BAND_MULTIPLIER, mult)), 2)
    if mark_applied:
        AgentLearningMemory.objects.filter(id=rule.id).update(times_applied=F("times_applied") + 1)
    return bounded


def _compute_distilled_rule_text(
    *,
    scope_key: str,
    country_iso3: str,
    target_metric: str,
    horizon: str,
    latest_fc_id: Optional[int] = None,
    latest_actual: Optional[float] = None,
    latest_abs_error: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    from apps.platform_core.models import ForecastPredictionLog

    metric = (target_metric or "").strip().lower()
    horiz = (horizon or "hourly").strip().lower()
    qs = ForecastPredictionLog.objects.filter(
        verified_at__isnull=False,
        target_metric=metric,
        horizon=horiz,
    )
    if metric not in GLOBAL_COMMODITY_METRICS:
        qs = qs.filter(country_iso3=(country_iso3 or "EGY").upper())

    recent = list(qs.order_by("-verified_at", "-id")[:40])
    if not recent:
        return None
    n = len(recent)
    hits = sum(1 for r in recent if r.within_band)
    band_misses = n - hits
    hit_rate = hits / n
    errs = [float(r.abs_error) for r in recent if r.abs_error is not None]
    mean_err = sum(errs) / len(errs) if errs else float(latest_abs_error or 0.0)
    nvr_eval = [r for r in recent if r.news_matched_reality is not None]
    false_alarms = sum(1 for r in nvr_eval if r.news_matched_reality is False)

    if hit_rate < 0.88:
        band_mult = min(MAX_BAND_MULTIPLIER, max(1.15, 1.0 + (0.90 - hit_rate) * 2.2))
    elif band_misses > 0:
        band_mult = min(1.25, 1.05 + 0.05 * min(4, band_misses))
    elif hit_rate >= 0.98 and n >= 20:
        band_mult = 0.95
    else:
        band_mult = 1.0
    band_mult = round(max(MIN_BAND_MULTIPLIER, min(MAX_BAND_MULTIPLIER, band_mult)), 2)

    scope_label = f"Global {metric}" if metric in GLOBAL_COMMODITY_METRICS else f"{(country_iso3 or 'EGY').upper()} {metric}"
    latest_note = (
        f" Latest observed={latest_actual:.2f} (err={latest_abs_error:.2f})."
        if latest_actual is not None and latest_abs_error is not None
        else ""
    )
    lesson_text = (
        f"Distilled calibration for {scope_label} ({horiz}): band_mult={band_mult:.2f}x "
        f"across last {n} verified checks (band hit {hit_rate * 100:.1f}%, MAE {mean_err:.3f}, "
        f"news false alarms {false_alarms}/{len(nvr_eval)}).{latest_note}"
    )
    ev_ref = f"FC-{latest_fc_id}" if latest_fc_id else f"FC-{recent[0].id}"
    return {
        "scope_key": scope_key,
        "lesson_text": lesson_text,
        "evidence_ref": ev_ref,
        "band_mult": band_mult,
        "confidence_score": round(min(0.98, 0.82 + min(0.16, n * 0.004)), 2),
    }


def _upsert_distilled_forecast_rule(fc, actual: float, abs_error: float) -> Optional[Any]:
    from apps.platform_core.models import AgentLearningMemory

    scope_key = canonical_forecast_scope_key(fc.country_iso3, fc.target_metric, fc.horizon)
    spec = _compute_distilled_rule_text(
        scope_key=scope_key,
        country_iso3=fc.country_iso3,
        target_metric=fc.target_metric,
        horizon=fc.horizon,
        latest_fc_id=fc.id,
        latest_actual=actual,
        latest_abs_error=abs_error,
    )
    if not spec:
        return None

    existing_qs = AgentLearningMemory.objects.filter(
        agent_name="TruthAuditor-Agent",
        lesson_type="forecasting_rule",
        scope_key=scope_key,
    ).order_by("-updated_at", "-id")
    existing = existing_qs.first()
    if existing:
        existing_qs.exclude(id=existing.id).delete()
        existing.lesson_text = spec["lesson_text"][:600]
        existing.evidence_ref = spec["evidence_ref"][:120]
        existing.confidence_score = spec["confidence_score"]
        existing.outcome = "miss_corrected"
        existing.is_active = True
        existing.save(update_fields=["lesson_text", "evidence_ref", "confidence_score", "outcome", "is_active", "updated_at"])
        return existing

    return AgentLearningMemory.objects.create(
        agent_name="TruthAuditor-Agent",
        lesson_type="forecasting_rule",
        outcome="miss_corrected",
        scope_key=scope_key[:120],
        lesson_text=spec["lesson_text"][:600],
        evidence_ref=spec["evidence_ref"][:120],
        confidence_score=spec["confidence_score"],
        is_active=True,
    )


def consolidate_truth_auditor_learnings(recalibrate_source_weights: bool = False) -> Dict[str, Any]:
    """
    Compacts legacy per-tick TruthAuditor-Agent rows (un-namespaced scope_key without ':')
    into one distilled calibration rule per (scope, metric, horizon), preserving all
    non-TruthAuditor rules untouched. Optionally replays verified forecasts to calibrate
    NewsSourceConfig.empirical_trust_weight using fuzzy brand matching.
    """
    from apps.platform_core.models import AgentLearningMemory, ForecastPredictionLog, NewsSourceConfig
    from apps.realtime.models import NewsHeadline

    legacy_qs = AgentLearningMemory.objects.filter(
        agent_name="TruthAuditor-Agent",
        lesson_type="forecasting_rule",
    ).exclude(scope_key__contains=":")
    legacy_removed = legacy_qs.count()
    legacy_qs.delete()

    # Rebuild distilled rules for every verified (scope, metric, horizon) that recorded misses
    miss_rows = ForecastPredictionLog.objects.filter(verified_at__isnull=False).filter(
        within_band=False
    ) | ForecastPredictionLog.objects.filter(verified_at__isnull=False, news_matched_reality=False)
    seen_scopes = set()
    distilled_count = 0
    for fc in miss_rows.order_by("-verified_at", "-id"):
        sk = canonical_forecast_scope_key(fc.country_iso3, fc.target_metric, fc.horizon)
        if sk in seen_scopes:
            continue
        seen_scopes.add(sk)
        if _upsert_distilled_forecast_rule(fc, float(fc.actual_value or 0.0), float(fc.abs_error or 0.0)):
            distilled_count += 1

    weights_updated = 0
    if recalibrate_source_weights:
        configs = list(NewsSourceConfig.objects.all())
        delta_by_cfg_id: Dict[int, float] = {}
        eval_rows = ForecastPredictionLog.objects.filter(
            verified_at__isnull=False,
            news_matched_reality__isnull=False,
        ).order_by("verified_at")
        for fc in eval_rows:
            if not fc.triggering_news_ids:
                continue
            srcs = set(NewsHeadline.objects.filter(id__in=fc.triggering_news_ids).values_list("source", flat=True))
            for src_name in srcs:
                cfg = match_news_source_config(src_name, configs=configs)
                if not cfg:
                    continue
                delta = 0.06 if fc.news_matched_reality else -0.12
                cur = delta_by_cfg_id.get(cfg.id, 1.0)
                delta_by_cfg_id[cfg.id] = round(max(MIN_TRUST_WEIGHT, min(MAX_TRUST_WEIGHT, cur + delta)), 3)
        for cfg in configs:
            if cfg.id in delta_by_cfg_id and abs(float(cfg.empirical_trust_weight or 1.0) - delta_by_cfg_id[cfg.id]) > 1e-6:
                cfg.empirical_trust_weight = delta_by_cfg_id[cfg.id]
                cfg.save(update_fields=["empirical_trust_weight", "updated_at"])
                weights_updated += 1

    return {
        "legacy_removed": legacy_removed,
        "distilled_rules": distilled_count,
        "weights_updated": weights_updated,
        "total_active_lessons": AgentLearningMemory.objects.filter(is_active=True).count(),
    }
RESOLVABLE_METRICS = {
    "gold_spot",
    "gold_21k",
    "brent_oil",
    "fx_rate",
    "realtime_gdp",
    "gdp_annual",
    "cpi_monthly",
    "cpi_annual",
    "country_risk",
}


def _fresh_commodity(symbol: str, predicted_at):
    """Returns latest observed commodity quote recorded no earlier than the prediction window."""
    from apps.realtime.models import CommodityLivePrice
    min_ts = (predicted_at - timedelta(minutes=5)) if predicted_at else None
    qs = CommodityLivePrice.objects.filter(symbol=symbol)
    if min_ts is not None:
        qs = qs.filter(timestamp__gte=min_ts)
    return qs.order_by("-timestamp").first()


def _resolve_observed_actual(fc) -> Optional[float]:
    """
    Resolves the genuine observed market or official macro value for a matured
    ForecastPredictionLog row. Returns None cleanly when no fresh real observation exists.
    """
    from apps.warehouse.models import MacroObservation

    metric = (fc.target_metric or "").strip().lower()
    iso = (fc.country_iso3 or "EGY").upper()

    if metric == "gold_spot":
        row = _fresh_commodity("GC=F", fc.predicted_at)
        return round(float(row.price), 4) if row else None

    if metric == "gold_21k":
        gc = _fresh_commodity("GC=F", fc.predicted_at)
        egp = _fresh_commodity("EGP=X", fc.predicted_at)
        if not gc or not egp:
            return None
        return round((float(gc.price) / 31.1035) * (21.0 / 24.0) * float(egp.price), 4)

    if metric == "brent_oil":
        row = _fresh_commodity("BZ=F", fc.predicted_at)
        return round(float(row.price), 4) if row else None

    if metric == "fx_rate":
        pair = COUNTRY_FX_SYMBOL.get(iso)
        if pair:
            fx_sym = pair[0]
        elif iso in USD_PEGGED_ISOS and (fc.baseline_value is None or not (0.5 <= float(fc.baseline_value) <= 2.5)):
            return None
        else:
            fx_sym = "EGP=X" if iso == "EGY" else "EURUSD=X"
        row = _fresh_commodity(fx_sym, fc.predicted_at)
        return round(float(row.price), 4) if row else None

    if metric in ("realtime_gdp", "gdp_annual"):
        target_yr = fc.target_due_at.year if fc.target_due_at else timezone.now().year
        ob = (
            MacroObservation.objects.filter(
                country__iso3=iso,
                indicator__indicator_code="NY.GDP.MKTP.KD.ZG",
                value__isnull=False,
                year__gte=target_yr,
            )
            .order_by("-year")
            .first()
        )
        return round(float(ob.value), 4) if ob else None

    if metric in ("cpi_monthly", "cpi_annual"):
        target_yr = fc.target_due_at.year if fc.target_due_at else timezone.now().year
        ob = (
            MacroObservation.objects.filter(
                country__iso3=iso,
                indicator__indicator_code="FP.CPI.TOTL.ZG",
                value__isnull=False,
                year__gte=target_yr,
            )
            .order_by("-year")
            .first()
        )
        return round(float(ob.value), 4) if ob else None

    if metric == "country_risk":
        from src.early_warning.chronic_hardship import load_chronic_dossiers
        dos = (load_chronic_dossiers() or {}).get("countries", {}).get(iso)
        val = extract_country_risk_score(dos)
        return round(float(val), 4) if val is not None else None

    # Unknown or unobservable metric -> cleanly return None (Review Focus #3)
    return None


def audit_matured_predictions(now=None) -> Dict[str, Any]:
    """
    Audits all due unverified ForecastPredictionLog rows against observed actuals.
    Calibrates NewsSourceConfig.empirical_trust_weight in [0.3, 1.8] and feeds
    verified misses into Living RAG & AgentLearningMemory.
    """
    from apps.platform_core.models import ForecastPredictionLog, NewsSourceConfig
    from apps.realtime.models import NewsHeadline
    from src.llm.living_rag import upsert_rag_document

    now = now or timezone.now()
    all_source_configs = list(NewsSourceConfig.objects.all())
    base_due = ForecastPredictionLog.objects.filter(verified_at__isnull=True, target_due_at__lte=now)
    # Count unobservable metrics separately so they can NEVER starve resolvable rows in the 200-item batch!
    skipped_unresolvable = base_due.exclude(target_metric__in=RESOLVABLE_METRICS).count()
    due_qs = base_due.filter(target_metric__in=RESOLVABLE_METRICS).order_by("target_due_at")

    verified_count = 0
    hits_count = 0
    misses_count = 0
    skipped_missing_actual = skipped_unresolvable
    weight_adjustments: List[Dict[str, Any]] = []

    for fc in due_qs[:200]:
        actual = _resolve_observed_actual(fc)
        if actual is None:
            skipped_missing_actual += 1
            continue

        within_band = bool(fc.predicted_low <= actual <= fc.predicted_high)
        abs_error = round(abs(actual - fc.predicted_mid), 4)

        direction_correct = None
        news_matched = None
        if fc.baseline_value is not None:
            actual_delta = actual - fc.baseline_value
            pred_delta = fc.predicted_mid - fc.baseline_value
            tol = max(0.0005 * abs(fc.baseline_value), 1e-6)
            if abs(actual_delta) <= tol and abs(pred_delta) <= tol:
                direction_correct = True
            else:
                direction_correct = bool((actual_delta >= 0 and pred_delta >= 0) or (actual_delta < 0 and pred_delta < 0))

            # On closed/weekend markets (flat price within tolerance), do NOT penalize reputable news sources
            if abs(actual_delta) <= tol:
                news_matched = None if fc.news_signal_direction in ("up", "down") else within_band
            elif fc.news_signal_direction == "up":
                news_matched = bool(actual_delta > 0)
            elif fc.news_signal_direction == "down":
                news_matched = bool(actual_delta < 0)
            elif fc.news_signal_direction == "neutral":
                news_matched = within_band

        fc.actual_value = actual
        fc.verified_at = now
        fc.within_band = within_band
        fc.direction_correct = direction_correct
        fc.abs_error = abs_error
        fc.news_matched_reality = news_matched
        fc.save(
            update_fields=[
                "actual_value",
                "verified_at",
                "within_band",
                "direction_correct",
                "abs_error",
                "news_matched_reality",
            ]
        )
        verified_count += 1
        if within_band:
            hits_count += 1
        else:
            misses_count += 1

        # Calibrate triggering news sources' empirical_trust_weight strictly in [0.3, 1.8]
        if fc.triggering_news_ids and news_matched is not None:
            sources = set(
                NewsHeadline.objects.filter(id__in=fc.triggering_news_ids).values_list("source", flat=True)
            )
            for src_name in sources:
                if not src_name:
                    continue
                cfg = match_news_source_config(src_name, configs=all_source_configs)
                if not cfg:
                    continue
                old_w = float(cfg.empirical_trust_weight or 1.0)
                delta = 0.06 if news_matched else -0.12
                new_w = round(max(MIN_TRUST_WEIGHT, min(MAX_TRUST_WEIGHT, old_w + delta)), 3)
                if new_w != old_w:
                    cfg.empirical_trust_weight = new_w
                    cfg.save(update_fields=["empirical_trust_weight", "updated_at"])
                    weight_adjustments.append({
                        "source": cfg.name,
                        "old_weight": old_w,
                        "new_weight": new_w,
                        "news_matched_reality": news_matched,
                    })

        # Feed verified misses into Living Hybrid RAG & distilled Agent Self-Learning Memory!
        if (not within_band) or (news_matched is False):
            lesson = (
                f"Forecast miss on {fc.country_iso3} {fc.target_metric} ({fc.horizon}): "
                f"predicted [{fc.predicted_low:.2f}, {fc.predicted_mid:.2f}, {fc.predicted_high:.2f}] "
                f"vs observed {actual:.2f} (abs error {abs_error:.2f}); "
                f"news signal '{fc.news_signal_direction}' matched_reality={news_matched}. "
                f"Recalibrate band width and down-weight false-alarm sources before next cycle."
            )
            upsert_rag_document(
                doc_key=f"forecast_miss:{fc.id}",
                doc_type="track_record_lesson",
                country_iso3=fc.country_iso3,
                title=f"Truth Audit Miss Lesson — {fc.country_iso3} {fc.target_metric} ({fc.horizon})",
                content_en=lesson,
                metadata_json={"source_label": "ATLAS Truth Auditor", "forecast_id": fc.id, "horizon": fc.horizon},
                source_updated_at=now,
            )
            _upsert_distilled_forecast_rule(fc, actual=actual, abs_error=abs_error)

    return {
        "audited_at": now.isoformat(),
        "verified_count": verified_count,
        "hits_count": hits_count,
        "misses_count": misses_count,
        "skipped_missing_actual": skipped_missing_actual,
        "weight_adjustments": weight_adjustments,
    }


def get_truth_accuracy_summary() -> Dict[str, Any]:
    """Aggregates live multi-horizon hit rates, MAE, News-vs-Reality match rate, and source credibility."""
    from apps.platform_core.models import ForecastPredictionLog, NewsSourceConfig

    by_horizon: Dict[str, Dict[str, Any]] = {}
    for h in ("hourly", "daily", "monthly", "annual"):
        qs_all = ForecastPredictionLog.objects.filter(horizon=h)
        ver = list(qs_all.filter(verified_at__isnull=False))
        pend = qs_all.filter(verified_at__isnull=True).count()
        n = len(ver)
        band_hits = sum(1 for r in ver if r.within_band)
        dir_eval = [r for r in ver if r.direction_correct is not None]
        dir_hits = sum(1 for r in dir_eval if r.direction_correct)
        errs = [float(r.abs_error) for r in ver if r.abs_error is not None]
        by_horizon[h] = {
            "verified": n,
            "pending": pend,
            "band_hit_rate_pct": round((band_hits / n) * 100.0, 1) if n else None,
            "direction_hit_rate_pct": round((dir_hits / len(dir_eval)) * 100.0, 1) if dir_eval else None,
            "mae": round(sum(errs) / len(errs), 3) if errs else None,
        }

    nvr_rows = list(
        ForecastPredictionLog.objects.filter(verified_at__isnull=False, news_matched_reality__isnull=False)
    )
    nvr_total = len(nvr_rows)
    nvr_matched = sum(1 for r in nvr_rows if r.news_matched_reality)
    nvr_false = nvr_total - nvr_matched

    sources = [
        {
            "name": s.name,
            "trust_tier": s.trust_tier,
            "empirical_trust_weight": round(float(s.empirical_trust_weight or 1.0), 3),
            "status_badge": (
                "High Empirical Accuracy"
                if (s.empirical_trust_weight or 1.0) >= 1.15
                else ("Down-Weighted (Noise)" if (s.empirical_trust_weight or 1.0) <= 0.80 else "Calibrated Baseline")
            ),
        }
        for s in NewsSourceConfig.objects.all().order_by("-empirical_trust_weight", "name")[:20]
    ]

    recent_verified = [
        {
            "id": r.id,
            "horizon": r.horizon,
            "country_iso3": r.country_iso3,
            "target_metric": r.target_metric,
            "predicted_range": [r.predicted_low, r.predicted_mid, r.predicted_high],
            "actual_value": r.actual_value,
            "within_band": r.within_band,
            "abs_error": r.abs_error,
            "news_signal_direction": r.news_signal_direction,
            "news_matched_reality": r.news_matched_reality,
            "verified_at": r.verified_at.isoformat() if r.verified_at else None,
        }
        for r in ForecastPredictionLog.objects.filter(verified_at__isnull=False).order_by("-verified_at")[:15]
    ]

    return {
        "multi_horizon_accuracy": by_horizon,
        "news_vs_reality": {
            "total_evaluated": nvr_total,
            "matched_count": nvr_matched,
            "false_alarm_count": nvr_false,
            "match_rate_pct": round((nvr_matched / nvr_total) * 100.0, 1) if nvr_total else None,
        },
        "source_credibility_leaderboard": sources,
        "recent_verified_forecasts": recent_verified,
    }
