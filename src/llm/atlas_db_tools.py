"""
ATLAS Database-Grounded Agentic RAG Tools (Memory-Safe, Zero Emojis)
====================================================================
Provides deterministic SQLite / 222-Economy Dossier query tools for Ask ATLAS AI:
  1. Live 222-Economy Missing-Data Audit (N/A / null indicator checks across all 222 economies)
  2. Live 222-Economy Global Rankings (Top-N / Bottom-N by 2026 GDP growth, CPI, debt, unemployment, risk)
  3. Specific Country / Side-by-Side Comparison Warehouse Lookup (EN & AR country names + uppercase ISO3)
  4. Verified Admin-Only Live System Telemetry (bugs, autonomous releases, RAG & learning memory — RBAC-gated)
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from django.utils import timezone

_ARABIC_COUNTRY_ALIASES: Dict[str, str] = {
    "مصر": "EGY",
    "السعودية": "SAU",
    "الامارات": "ARE",
    "الإمارات": "ARE",
    "دبي": "ARE",
    "قطر": "QAT",
    "الكويت": "KWT",
    "البحرين": "BHR",
    "عمان": "OMN",
    "الاردن": "JOR",
    "الأردن": "JOR",
    "لبنان": "LBN",
    "المغرب": "MAR",
    "تونس": "TUN",
    "الجزائر": "DZA",
    "العراق": "IRQ",
    "سوريا": "SYR",
    "تركيا": "TUR",
    "امريكا": "USA",
    "أمريكا": "USA",
    "الولايات المتحدة": "USA",
    "الصين": "CHN",
    "روسيا": "RUS",
    "الهند": "IND",
    "باكستان": "PAK",
    "المانيا": "DEU",
    "ألمانيا": "DEU",
    "فرنسا": "FRA",
    "بريطانيا": "GBR",
    "انجلترا": "GBR",
    "اليابان": "JPN",
    "البرازيل": "BRA",
    "كندا": "CAN",
    "ايطاليا": "ITA",
    "إيطاليا": "ITA",
    "اسبانيا": "ESP",
    "إسبانيا": "ESP",
    "السودان": "SDN",
    "اليمن": "YEM",
    "ليبيا": "LBY",
}

_ENGLISH_COUNTRY_ALIASES: Dict[str, str] = {
    "egypt": "EGY",
    "united states": "USA",
    "u.s.": "USA",
    "america": "USA",
    "united arab emirates": "ARE",
    "uae": "ARE",
    "dubai": "ARE",
    "saudi arabia": "SAU",
    "saudi": "SAU",
    "united kingdom": "GBR",
    "britain": "GBR",
    "england": "GBR",
    "china": "CHN",
    "india": "IND",
    "pakistan": "PAK",
    "turkey": "TUR",
    "turkiye": "TUR",
    "germany": "DEU",
    "france": "FRA",
    "japan": "JPN",
    "russia": "RUS",
    "brazil": "BRA",
    "canada": "CAN",
    "qatar": "QAT",
    "kuwait": "KWT",
    "jordan": "JOR",
    "morocco": "MAR",
    "lebanon": "LBN",
    "cuba": "CUB",
    "eritrea": "ERI",
}

_MISSING_PATTERNS = re.compile(
    r"(\bn\s*/\s*a\b|\bn\.?a\.?\b|\bnull\b|\bmissing\b|\bno\s+data\b|\bempty\b|\bwithout\b|"
    r"\bunknown\b|\bunavailable\b|فارغ|مفقود|ناقصة|ناقص|لا\s*يوجد|بدون\s*بيانات)",
    re.IGNORECASE,
)

_RANKING_PATTERNS = re.compile(
    r"(\bbest\b|\btop\b|\bhighest\b|\blargest\b|\bbiggest\b|\bstrongest\b|\bfastest\b|"
    r"\bworst\b|\blowest\b|\bsmallest\b|\bweakest\b|\bslowest\b|\brank(?:ing|ings|ed)?\b|"
    r"\bleaders?\b|أفضل|افضل|أعلى|اعلى|أقوى|اقوى|أسوأ|اسوأ|أقل|اقل|أكبر|اكبر|ترتيب)",
    re.IGNORECASE,
)

_WORST_OR_LOWEST_PATTERNS = re.compile(
    r"(\bworst\b|\blowest\b|\bsmallest\b|\bweakest\b|\bslowest\b|\bbottom\b|أسوأ|اسوأ|أقل|اقل)",
    re.IGNORECASE,
)

_ADMIN_TELEMETRY_PATTERNS = re.compile(
    r"(\bbugs?\b|\breleases?\b|\bagents?\b|\brag\b|\btelemetry\b|\berror\s*logs?\b|"
    r"\blearning\s*memory\b|\bsystem\s*status\b|\bplatform\s*health\b|\bautonomous\b|"
    r"\bopen\s+issues?\b|أعطال|بلاغات|حالة\s+النظام)",
    re.IGNORECASE,
)


def _detect_metric_spec(q_low: str) -> Optional[Dict[str, Any]]:
    """Identifies the macroeconomic metric referenced in a user query."""
    has_country_noun = bool(
        re.search(r"\b(countr(?:y|ies)|econom(?:y|ies)|nations?|states?|دول|دولة|اقتصاد)\b", q_low)
    )
    if re.search(r"\b(gdp|gross\s+domestic)\b", q_low) or (
        has_country_noun and re.search(r"\bgpa\b", q_low)
    ) or any(t in q_low for t in ("الناتج", "نمو اقتصادي", "النمو")):
        return {
            "key": "gdp_growth",
            "label": "Real GDP Growth (%)",
            "indicator_code": "NY.GDP.MKTP.KD.ZG",
            "unit": "%",
        }
    if re.search(r"\b(cpi|inflation|prices?)\b", q_low) or any(t in q_low for t in ("تضخم", "الأسعار", "الاسعار")):
        return {
            "key": "cpi",
            "label": "CPI Inflation (%)",
            "indicator_code": "FP.CPI.TOTL.ZG",
            "unit": "%",
        }
    if re.search(r"\bdebt\b", q_low) or any(t in q_low for t in ("دين", "ديون", "المديونية")):
        return {
            "key": "debt_gdp",
            "label": "Public Debt (% of GDP, 2026)",
            "indicator_code": "DT.DOD.DECT.GN.ZS",
            "unit": "% of GDP",
        }
    if re.search(r"\bunemploy", q_low) or "بطالة" in q_low:
        return {
            "key": "unemployment",
            "label": "Unemployment Rate (%)",
            "indicator_code": None,
            "unit": "%",
        }
    if re.search(r"\b(risk|crisis|hardship|stress)\b", q_low) or any(t in q_low for t in ("مخاطر", "أزمة", "ازمة")):
        return {
            "key": "risk",
            "label": "Composite Crisis Risk (%)",
            "indicator_code": None,
            "unit": "%",
        }
    if re.search(r"\beconom(?:y|ies)\b", q_low) or "اقتصاد" in q_low:
        return {
            "key": "gdp_growth",
            "label": "Real GDP Growth (%)",
            "indicator_code": "NY.GDP.MKTP.KD.ZG",
            "unit": "%",
        }
    return None


def _extract_dossier_metric(dos: Dict[str, Any], metric_key: str) -> Tuple[Optional[float], str]:
    imf = dos.get("imf_latest") or {}
    if metric_key == "gdp_growth":
        if imf.get("gdp_growth_2026") is not None:
            return float(imf["gdp_growth_2026"]), "2026"
        if imf.get("gdp_growth_2025") is not None:
            return float(imf["gdp_growth_2025"]), "2025"
        return None, "2025-2026"
    if metric_key == "cpi":
        if imf.get("cpi_2026") is not None:
            return float(imf["cpi_2026"]), "2026"
        if imf.get("cpi_2025") is not None:
            return float(imf["cpi_2025"]), "2025"
        return None, "2025-2026"
    if metric_key == "debt_gdp":
        if imf.get("debt_gdp_2026") is not None:
            return float(imf["debt_gdp_2026"]), "2026"
        return None, "2026"
    if metric_key == "unemployment":
        if imf.get("unemp_latest") is not None:
            return float(imf["unemp_latest"]), "latest"
        return None, "latest"
    if metric_key == "risk":
        val = dos.get("true_composite_risk_pct")
        if val is not None:
            return float(val), "2026"
        return None, "2026"
    return None, "2026"


def _match_countries_in_query(question: str, dossiers: Dict[str, Dict[str, Any]], user_iso3: str) -> List[str]:
    """Matches specific countries mentioned in the query without false uppercase/lowercase collisions."""
    q = question or ""
    q_low = q.lower()
    matched: List[str] = []

    def _add(iso: str) -> None:
        iso_u = (iso or "").upper()
        if iso_u in dossiers and iso_u not in matched:
            matched.append(iso_u)

    # 1. Explicit uppercase ISO3 codes (never match lowercase words like "are", "can", "per", "ton")
    for token in re.findall(r"\b([A-Z]{3})\b", q):
        if token in dossiers:
            _add(token)

    # 2. Arabic country names
    for ar_name, iso in _ARABIC_COUNTRY_ALIASES.items():
        if ar_name in q:
            _add(iso)

    # 3. English common aliases
    for en_name, iso in _ENGLISH_COUNTRY_ALIASES.items():
        if re.search(rf"(?<!\w){re.escape(en_name)}(?!\w)", q_low):
            _add(iso)

    # 4. Full canonical names from the 222-economy dossier (word length >= 4)
    for iso, dos in dossiers.items():
        raw_name = (dos.get("name") or "").split(",")[0].strip().lower()
        if len(raw_name) >= 4 and re.search(rf"(?<!\w){re.escape(raw_name)}(?!\w)", q_low):
            _add(iso)

    return matched[:5]


def run_atlas_agent_tools(
    question: str,
    user_iso3: str = "EGY",
    user_role: str = "citizen",
) -> Dict[str, Any]:
    """
    Executes deterministic read-only ATLAS warehouse & dossier tools matching the question.
    Returns structured results + concise prompt block for grounded LLM synthesis.
    """
    from apps.platform_core.models import (
        AgentLearningMemory,
        AutonomousRelease,
        BugReport,
        RAGKnowledgeDocument,
    )
    from apps.realtime.models import CommodityLivePrice, NewsHeadline
    from apps.warehouse.models import Country, MacroObservation
    from src.early_warning.chronic_hardship import load_chronic_dossiers

    q = (question or "").strip()
    q_low = q.lower()
    now_utc = timezone.now()
    today_str = now_utc.strftime("%Y-%m-%d %H:%M UTC")

    dossiers = (load_chronic_dossiers() or {}).get("countries", {})
    metric = _detect_metric_spec(q_low)

    tools_triggered: List[str] = []
    context_sections: List[str] = []
    structured_data: Dict[str, Any] = {
        "today_utc": today_str,
        "dossier_country_count": len(dossiers),
        "sqlite_country_count": Country.objects.count(),
        "rag_doc_count": RAGKnowledgeDocument.objects.count(),
    }

    latest_price = CommodityLivePrice.objects.order_by("-timestamp").values_list("timestamp", flat=True).first()
    latest_news = NewsHeadline.objects.filter(is_relevant=True).order_by("-published_at").values_list("published_at", flat=True).first()
    context_sections.append(
        f"System Clock & Freshness: Current Date = {today_str} | Monitored Dossier Economies = {len(dossiers)} | "
        f"SQLite Countries = {structured_data['sqlite_country_count']} | Living RAG Docs = {structured_data['rag_doc_count']} | "
        f"Latest Market Sync = {latest_price.strftime('%Y-%m-%d %H:%M UTC') if latest_price else 'N/A'} | "
        f"Latest News Sync = {latest_news.strftime('%Y-%m-%d %H:%M UTC') if latest_news else 'N/A'}"
    )

    # Tool 1: Live 222-Economy Missing-Data Audit
    is_missing_query = bool(_MISSING_PATTERNS.search(q))
    if is_missing_query:
        target_metric = metric or {
            "key": "gdp_growth",
            "label": "Real GDP Growth (%)",
            "indicator_code": "NY.GDP.MKTP.KD.ZG",
            "unit": "%",
        }
        missing_list: List[str] = []
        for iso in sorted(dossiers.keys()):
            val, _ = _extract_dossier_metric(dossiers[iso], target_metric["key"])
            if val is None:
                cname = (dossiers[iso].get("name") or iso).strip()
                missing_list.append(f"{cname} ({iso})")

        sqlite_missing_isos: List[str] = []
        ind_code = target_metric.get("indicator_code")
        if ind_code:
            present_ids = set(
                MacroObservation.objects.filter(indicator_id=ind_code, value__isnull=False)
                .values_list("country_id", flat=True)
                .distinct()
            )
            sqlite_missing_isos = list(
                Country.objects.exclude(iso3__in=present_ids).values_list("name", "iso3").order_by("iso3")
            )

        tools_triggered.append("Live 222-Economy Missing-Data Audit")
        structured_data["missing_audit"] = {
            "metric": target_metric["label"],
            "na_count": len(missing_list),
            "countries": missing_list,
            "sqlite_missing_count": len(sqlite_missing_isos),
        }
        sqlite_note = ""
        if ind_code:
            sqlite_preview = ", ".join(f"{n} ({i})" for n, i in sqlite_missing_isos[:15])
            sqlite_note = (
                f"\nSQLite Warehouse ({ind_code} historical observations missing non-null values): "
                f"{len(sqlite_missing_isos)} countries"
                + (f" [{sqlite_preview}{'...' if len(sqlite_missing_isos) > 15 else ''}]" if sqlite_preview else "")
            )
        context_sections.append(
            f"TOOL 1 — Live 222-Economy Missing-Data Audit ({target_metric['label']}):\n"
            f"Count with N/A or null 2025-2026 {target_metric['label']} in ATLAS 222-economy dossier = {len(missing_list)} out of {len(dossiers)}:\n"
            + (", ".join(missing_list) if missing_list else "None (all monitored economies have non-null values).")
            + sqlite_note
        )

    # Tool 2: Live 222-Economy Global Rankings
    is_ranking_query = bool(_RANKING_PATTERNS.search(q))
    if is_ranking_query and not is_missing_query:
        target_metric = metric or {
            "key": "gdp_growth",
            "label": "Real GDP Growth (%)",
            "indicator_code": "NY.GDP.MKTP.KD.ZG",
            "unit": "%",
        }
        scored: List[Tuple[float, str, str, str]] = []
        for iso, dos in dossiers.items():
            val, yr = _extract_dossier_metric(dos, target_metric["key"])
            if val is not None:
                cname = (dos.get("name") or iso).split(",")[0].strip()
                scored.append((val, iso, cname, yr))

        # For CPI / unemployment / debt / risk, "best" means lowest unless "highest" was explicitly asked
        ascending = bool(_WORST_OR_LOWEST_PATTERNS.search(q))
        if target_metric["key"] in ("cpi", "debt_gdp", "unemployment", "risk") and not re.search(
            r"\b(highest|worst|largest|biggest|أعلى|اعلى|أسوأ|اسوأ|أكبر|اكبر)\b", q_low
        ):
            ascending = True
        elif target_metric["key"] in ("cpi", "debt_gdp", "unemployment", "risk") and re.search(
            r"\b(lowest|best|أقل|اقل|أفضل|افضل)\b", q_low
        ):
            ascending = True

        scored.sort(key=lambda item: item[0], reverse=not ascending)
        top_n = scored[:12]
        direction_label = "Lowest" if ascending else "Highest / Top"

        tools_triggered.append("Live 222-Economy Global Rankings")
        structured_data["rankings"] = [
            {"iso3": iso, "name": cname, "value": round(val, 2), "year": yr, "unit": target_metric["unit"]}
            for val, iso, cname, yr in top_n
        ]
        rank_lines = [
            f"{idx}. {cname} ({iso}): {val:+.2f}{target_metric['unit']} ({yr})"
            if target_metric["key"] == "gdp_growth"
            else f"{idx}. {cname} ({iso}): {val:.2f}{target_metric['unit']} ({yr})"
            for idx, (val, iso, cname, yr) in enumerate(top_n, start=1)
        ]
        # Also compute SQLite latest observed GDP snapshot note if gdp_growth
        context_sections.append(
            f"TOOL 2 — Live 222-Economy Global Rankings ({direction_label} {target_metric['label']}, scanned {len(scored)}/{len(dossiers)} non-null economies):\n"
            + "\n".join(rank_lines)
        )

    # Tool 3: Specific Country / Comparison Live Lookup
    matched_isos = _match_countries_in_query(q, dossiers, user_iso3)
    if matched_isos:
        country_lines: List[str] = []
        country_payload: Dict[str, Any] = {}
        for iso in matched_isos:
            dos = dossiers.get(iso) or {}
            imf = dos.get("imf_latest") or {}
            hum = dos.get("human_indicators") or {}
            cname = dos.get("name") or iso
            latest_obs = list(
                MacroObservation.objects.filter(country_id=iso, value__isnull=False)
                .select_related("indicator")
                .order_by("-year")[:4]
            )
            obs_str = "; ".join(
                f"{o.indicator.name} ({o.year}): {o.value:.2f}" for o in latest_obs
            ) or "No recent SQLite MacroObservation rows"
            country_lines.append(
                f"- {cname} ({iso}) | Status: {dos.get('status_badge_en', 'Monitored')} | "
                f"Composite Risk: {dos.get('true_composite_risk_pct')}% | "
                f"2025->2026 GDP Growth: {imf.get('gdp_growth_2025')}% -> {imf.get('gdp_growth_2026')}% (2027: {imf.get('gdp_growth_2027')}%) | "
                f"CPI 2025->2026: {imf.get('cpi_2025')}% -> {imf.get('cpi_2026')}% | "
                f"Debt/GDP 2026: {imf.get('debt_gdp_2026')}% | Unemp: {imf.get('unemp_latest')}% | "
                f"Youth Unemp: {hum.get('youth_unemployment_pct')}% | SQLite Latest: {obs_str}"
            )
            country_payload[iso] = {
                "name": cname,
                "gdp_growth_2025": imf.get("gdp_growth_2025"),
                "gdp_growth_2026": imf.get("gdp_growth_2026"),
                "cpi_2026": imf.get("cpi_2026"),
                "debt_gdp_2026": imf.get("debt_gdp_2026"),
                "composite_risk_pct": dos.get("true_composite_risk_pct"),
            }
        tools_triggered.append(f"Live Warehouse Lookup ({', '.join(matched_isos)})")
        structured_data["countries"] = country_payload
        context_sections.append("TOOL 3 — Live Country Warehouse & Dossier Profiles:\n" + "\n".join(country_lines))

    # Tool 4: Verified Admin-Only Live System Telemetry (strict RBAC check — NEVER from user prompt text!)
    wants_admin_telemetry = bool(_ADMIN_TELEMETRY_PATTERNS.search(q))
    if wants_admin_telemetry and (user_role or "").lower() == "admin":
        open_bugs = list(
            BugReport.objects.filter(status="open")
            .order_by("-created_at")
            .values("bug_id", "severity", "page_path", "title")[:5]
        )
        solved_bugs_cnt = BugReport.objects.filter(status="solved").count()
        total_open_cnt = BugReport.objects.filter(status="open").count()
        recent_rels = list(
            AutonomousRelease.objects.order_by("-created_at")
            .values("release_id", "category", "status", "title")[:5]
        )
        active_mem_cnt = AgentLearningMemory.objects.filter(is_active=True).count()
        tools_triggered.append("Admin Live System Telemetry")
        structured_data["admin_telemetry"] = {
            "open_bugs_count": total_open_cnt,
            "solved_bugs_count": solved_bugs_cnt,
            "open_bugs": open_bugs,
            "recent_releases": recent_rels,
            "active_learning_rules": active_mem_cnt,
        }
        bug_str = ", ".join(f"{b['bug_id']} [{b['severity']}] {b['page_path']}: {b['title']}" for b in open_bugs) or "None"
        rel_str = ", ".join(f"{r['release_id']} ({r['category']}={r['status']}): {r['title']}" for r in recent_rels) or "None"
        context_sections.append(
            "TOOL 4 — Verified Admin Live System Telemetry:\n"
            f"Open Bugs: {total_open_cnt} | Solved Bugs: {solved_bugs_cnt} | Active AgentLearningMemory Rules: {active_mem_cnt}\n"
            f"Latest Open Bugs: {bug_str}\n"
            f"Latest Autonomous Releases: {rel_str}"
        )

    return {
        "tools_triggered": tools_triggered,
        "tool_context_text": "\n\n".join(context_sections),
        "structured_data": structured_data,
    }
