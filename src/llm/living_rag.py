"""
ATLAS Memory-Safe Living Hybrid RAG Engine
==========================================
Runs comfortably inside the 3.8 GB Azure VM with ZERO PyTorch / sentence-transformers
runtime imports. Combines:
  1. BM25-style lexical TF-IDF term matching (English + Arabic normalized tokens)
  2. Pure-NumPy 384-d cosine similarity (using precomputed neural ATLAS-CrisisEmbed
     vectors uploaded by GitHub Actions when available, or deterministic blake2b
     384-d word + character-trigram feature hashing locally)
  3. Country-priority boost + freshness decay + verified outcome weighting

Indexes 7 continuously refreshed knowledge channels into RAGKnowledgeDocument:
  - country_dossier       (222-economy chronic dossiers)
  - corridor_profile      (bilateral trade & chokepoint transmission maps)
  - macro_release         (official WDI / IMF / World Bank MacroObservation releases)
  - track_record_lesson   (verified TrackRecordEntry & ForecastPredictionLog lessons)
  - news_digest           (recent relevant NewsHeadline clusters)
  - citizen_pulse         (approved resident price & ground-truth reports)
  - agent_learning        (distilled AgentLearningMemory forecasting & domain rules)
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from django.utils import timezone

_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0600-\u06FF]+")
_STOPWORDS = {
    "the", "and", "for", "that", "with", "from", "this", "have", "were", "will",
    "into", "over", "about", "after", "under", "been", "are", "was", "not", "but",
    "can", "how", "why", "what", "when", "where", "your", "their", "our", "its",
}


def _tokenize(text: str) -> List[str]:
    raw = _TOKEN_RE.findall((text or "").lower())
    return [t for t in raw if len(t) >= 2 and t not in _STOPWORDS]


def compute_lightweight_384d(text: str) -> List[float]:
    """
    Deterministic, cross-process stable 384-d unit-normalized vector using
    pure-Python blake2b + NumPy (zero torch / sentence-transformers imports).
    Uses both whole-token and character 3-gram hashing so economic stem variants
    (e.g. inflation/inflationary, shipping/ship) share vector mass cleanly.
    """
    dim = 384
    vec = np.zeros(dim, dtype=np.float64)
    tokens = _tokenize(text)
    if not tokens:
        return [0.0] * dim

    counts = Counter(tokens)
    for tok, tf in counts.items():
        w = 1.0 + math.log(1.0 + tf)
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        h1 = int.from_bytes(digest[:4], "little")
        h2 = int.from_bytes(digest[4:], "little")
        sign1 = 1.0 if (h1 & 1) == 0 else -1.0
        sign2 = 1.0 if (h2 & 1) == 0 else -1.0
        vec[(h1 >> 1) % dim] += sign1 * w
        vec[(h2 >> 1) % dim] += sign2 * (0.5 * w)

        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                td = hashlib.blake2b(tri.encode("utf-8"), digest_size=4).digest()
                th = int.from_bytes(td, "little")
                vec[(th >> 1) % dim] += (0.25 * w) * (1.0 if (th & 1) == 0 else -1.0)

    norm = float(np.linalg.norm(vec))
    if norm > 1e-12:
        vec = vec / norm
    return [round(float(x), 6) for x in vec.tolist()]


def _cosine_np(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float64)
    b = np.asarray(vec_b, dtype=np.float64)
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def _content_hash(title: str, content_en: str, content_ar: str = "") -> str:
    payload = f"{title}\n{content_en}\n{content_ar}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:24]


def upsert_rag_document(
    *,
    doc_key: str,
    doc_type: str,
    country_iso3: str,
    title: str,
    content_en: str,
    content_ar: str = "",
    metadata_json: Optional[Dict[str, Any]] = None,
    source_updated_at=None,
) -> Tuple[Any, bool]:
    """
    Idempotently indexes a knowledge document into RAGKnowledgeDocument.
    Preserves precomputed 'neural_ci' embeddings whenever content hash is unchanged.
    """
    from apps.platform_core.models import RAGKnowledgeDocument

    chash = _content_hash(title, content_en, content_ar)
    meta = dict(metadata_json or {})
    meta["content_hash"] = chash
    existing = RAGKnowledgeDocument.objects.filter(doc_key=doc_key).first()

    if existing and (existing.metadata_json or {}).get("content_hash") == chash and existing.embedding_384d:
        return existing, False

    emb = compute_lightweight_384d(f"{title} {country_iso3} {content_en} {content_ar}")
    doc, created = RAGKnowledgeDocument.objects.update_or_create(
        doc_key=doc_key[:160],
        defaults={
            "doc_type": doc_type,
            "country_iso3": (country_iso3 or "GLB").upper()[:8],
            "title": (title or doc_key)[:240],
            "content_en": (content_en or "")[:4000],
            "content_ar": (content_ar or "")[:4000],
            "metadata_json": meta,
            "embedding_384d": emb,
            "embedding_source": "local_hash",
            "source_updated_at": source_updated_at or timezone.now(),
        },
    )
    return doc, created


def reindex_living_rag(
    country_filter: Optional[str] = None,
    max_docs: int = 800,
) -> Dict[str, Any]:
    """
    Synchronizes ATLAS's persistent Living Hybrid RAG store across official macro data,
    222-country dossiers, trade corridors, verified track-record lessons, news digests,
    resident ground-truth reports, and AgentLearningMemory.
    """
    from apps.platform_core.models import (
        AgentLearningMemory,
        CitizenGroundReport,
        ForecastPredictionLog,
        RAGKnowledgeDocument,
        TrackRecordEntry,
    )
    from apps.realtime.models import NewsHeadline
    from apps.warehouse.models import MacroObservation
    from src.early_warning.chronic_hardship import load_chronic_dossiers
    from src.llm.atlas_rag import REGIONAL_CORRIDOR_TERMS

    iso_filter = country_filter.strip().upper()[:3] if country_filter else None
    now = timezone.now()
    stats: Dict[str, Any] = {
        "total_indexed": 0,
        "created": 0,
        "updated": 0,
        "by_type": Counter(),
    }

    def _add(**kwargs) -> None:
        if stats["total_indexed"] >= max_docs:
            return
        _, created = upsert_rag_document(**kwargs)
        stats["total_indexed"] += 1
        stats["by_type"][kwargs["doc_type"]] += 1
        if created:
            stats["created"] += 1
        else:
            stats["updated"] += 1

    # 1. Macro releases (latest official World Bank / IMF MacroObservation per country)
    obs_qs = MacroObservation.objects.filter(value__isnull=False).select_related("country", "indicator")
    if iso_filter:
        obs_qs = obs_qs.filter(country__iso3=iso_filter)
    by_country_obs: Dict[str, List[str]] = {}
    for ob in obs_qs.order_by("country__iso3", "-year")[:2500]:
        iso = ob.country.iso3
        bucket = by_country_obs.setdefault(iso, [])
        if len(bucket) < 6:
            bucket.append(f"{ob.indicator.name} ({ob.indicator.indicator_code}, {ob.year}): {ob.value:.2f} [{ob.source}]")
    for iso, lines in by_country_obs.items():
        _add(
            doc_key=f"macro_release:{iso}",
            doc_type="macro_release",
            country_iso3=iso,
            title=f"Official Macro Release Summary — {iso}",
            content_en=f"Verified ATLAS warehouse observations for {iso}: " + " ; ".join(lines),
            metadata_json={"source_label": "ATLAS Warehouse (WDI/IMF)"},
            source_updated_at=now,
        )

    # 2. Country dossiers (all 222 economies — no arbitrary 80-country slice!)
    dossiers = (load_chronic_dossiers() or {}).get("countries", {})
    dossier_keys = [iso_filter] if (iso_filter and iso_filter in dossiers) else list(dossiers.keys())
    for iso in dossier_keys:
        dos = dossiers.get(iso) or {}
        if not dos:
            continue
        imf = dos.get("imf_latest") or {}
        name = dos.get("name") or iso
        content = (
            f"{name} ({iso}) macro profile: status {dos.get('status_badge_en', 'monitored')}, "
            f"CPI 2025 {imf.get('cpi_2025')}%, CPI 2026 {imf.get('cpi_2026')}%, "
            f"GDP growth 2025 {imf.get('gdp_growth_2025')}%, GDP growth 2026 {imf.get('gdp_growth_2026')}%, "
            f"debt/GDP 2026 {imf.get('debt_gdp_2026')}%, 5-year cumulative price multiplier "
            f"{imf.get('price_5y_multiplier', 1.0)}x."
        )
        _add(
            doc_key=f"country_dossier:{iso}",
            doc_type="country_dossier",
            country_iso3=iso,
            title=f"Country Economic Dossier — {name} ({iso})",
            content_en=content,
            metadata_json={"source_label": "ATLAS Chronic Hardship Dossier"},
            source_updated_at=now,
        )

    # 2b. Global 222-economy summary doc (missing/N/A GDP list + top 2026 GDP growth leaders)
    if not iso_filter and dossiers:
        na_gdp_names: List[str] = []
        gdp_ranked: List[Tuple[float, str, str]] = []
        for iso_k in sorted(dossiers.keys()):
            d_k = dossiers[iso_k] or {}
            imf_k = d_k.get("imf_latest") or {}
            g26 = imf_k.get("gdp_growth_2026")
            g25 = imf_k.get("gdp_growth_2025")
            val = g26 if g26 is not None else g25
            nm = (d_k.get("name") or iso_k).strip()
            if val is None:
                na_gdp_names.append(f"{nm} ({iso_k})")
            else:
                gdp_ranked.append((float(val), iso_k, nm.split(",")[0].strip()))
        gdp_ranked.sort(key=lambda x: x[0], reverse=True)
        top_gdp_str = ", ".join(f"{nm} ({iso_k}: {v:+.1f}%)" for v, iso_k, nm in gdp_ranked[:10])
        _add(
            doc_key="macro_release:GLOBAL_SUMMARY",
            doc_type="macro_release",
            country_iso3="GLB",
            title=f"Global {len(dossiers)}-Economy GDP Coverage, N/A Audit & 2026 Top Growth Leaders",
            content_en=(
                f"Across all {len(dossiers)} monitored economies, {len(na_gdp_names)} territories have N/A or null "
                f"2025-2026 GDP growth: {', '.join(na_gdp_names)}. "
                f"Top 2026 real GDP growth leaders: {top_gdp_str}."
            ),
            metadata_json={"source_label": "ATLAS Global Warehouse Summary"},
            source_updated_at=now,
        )

    # 3. Trade & Supply Corridor Profiles
    for iso, cfg in REGIONAL_CORRIDOR_TERMS.items():
        if iso_filter and iso != iso_filter:
            continue
        _add(
            doc_key=f"corridor_profile:{iso}",
            doc_type="corridor_profile",
            country_iso3=iso,
            title=f"Trade & Supply-Chain Corridor Map — {cfg.get('name_en', iso)}",
            content_en=cfg.get("trade_profile_en", "") + " Key corridors: " + ", ".join(cfg.get("corridor_terms", [])[:12]),
            content_ar=cfg.get("trade_profile_ar", ""),
            metadata_json={"source_label": "ATLAS Trade Corridor Registry"},
            source_updated_at=now,
        )

    # 4. Track Record & Verified Forecast Lessons
    tr_qs = TrackRecordEntry.objects.all().order_by("-verification_date")
    if iso_filter:
        tr_qs = tr_qs.filter(country_iso3=iso_filter)
    for tr in tr_qs[:40]:
        actual_txt = f"{tr.actual_value} {tr.unit}" if tr.actual_value is not None else "pending"
        _add(
            doc_key=f"track_record:{tr.id}",
            doc_type="track_record_lesson",
            country_iso3=tr.country_iso3,
            title=f"Verified Track Record ({tr.outcome_status.upper()}) — {tr.country_iso3} {tr.category}",
            content_en=(
                f"{tr.predicted_summary_en} (band {tr.predicted_low}..{tr.predicted_high} {tr.unit} on {tr.prediction_date}); "
                f"actual observed {actual_txt} ({tr.outcome_status}). Lesson: {tr.lesson_learned_en}"
            ),
            content_ar=tr.lesson_learned_ar or "",
            metadata_json={"source_label": "ATLAS Public Track Record", "outcome": tr.outcome_status},
            source_updated_at=now,
        )

    fc_qs = ForecastPredictionLog.objects.filter(verified_at__isnull=False).order_by("-verified_at")
    if iso_filter:
        fc_qs = fc_qs.filter(country_iso3=iso_filter)
    for fc in fc_qs[:40]:
        verdict = "within 90% band" if fc.within_band else "outside predicted band"
        _add(
            doc_key=f"forecast_audit:{fc.id}",
            doc_type="track_record_lesson",
            country_iso3=fc.country_iso3,
            title=f"Verified {fc.horizon.title()} Forecast — {fc.country_iso3} {fc.target_metric}",
            content_en=(
                f"{fc.horizon} forecast for {fc.country_iso3} {fc.target_metric}: predicted "
                f"[{fc.predicted_low:.2f}, {fc.predicted_mid:.2f}, {fc.predicted_high:.2f}], "
                f"actual {fc.actual_value:.2f} ({verdict}; abs error {fc.abs_error or 0.0:.2f}). "
                f"News signal: {fc.news_signal_direction} (matched reality={fc.news_matched_reality}). {fc.notes}"
            ),
            metadata_json={"source_label": "ATLAS Truth Auditor", "horizon": fc.horizon},
            source_updated_at=fc.verified_at,
        )

    # 5. Verified Recent News Digests
    news_qs = NewsHeadline.objects.filter(is_relevant=True).order_by("-published_at")
    if iso_filter:
        news_qs = news_qs.filter(location__icontains=iso_filter)
    for n in news_qs[:40]:
        iso = iso_filter or "GLB"
        m = re.search(r"\(([A-Z]{3})\)", n.location or "")
        if m:
            iso = m.group(1)
        _add(
            doc_key=f"news_digest:{n.id}",
            doc_type="news_digest",
            country_iso3=iso,
            title=f"{n.title[:200]}",
            content_en=f"[{n.source} | {n.topic_cluster} | {n.location}] {n.title}",
            metadata_json={"source_label": n.source or "Verified News Feed", "url": n.url},
            source_updated_at=n.published_at,
        )

    # 6. Resident Ground-Truth Pulse (strictly approved reports only — never flagged/spam)
    pulse_qs = CitizenGroundReport.objects.filter(status="approved").order_by("-created_at")
    if iso_filter:
        pulse_qs = pulse_qs.filter(country_iso3=iso_filter)
    for gr in pulse_qs[:25]:
        _add(
            doc_key=f"citizen_pulse:{gr.id}",
            doc_type="citizen_pulse",
            country_iso3=gr.country_iso3,
            title=f"Resident Pulse ({gr.country_iso3}/{gr.city or 'local'}) — {gr.pain_category}",
            content_en=f"Stress level {gr.stress_level}/5 on {gr.pain_category}: {gr.story}",
            metadata_json={"source_label": "ATLAS Voices From Inside"},
            source_updated_at=gr.created_at,
        )

    # 7. Active Agent Self-Learning Memory rules (forecasting / winning / avoid patterns)
    learn_qs = AgentLearningMemory.objects.filter(is_active=True).order_by("-confidence_score", "-created_at")
    for mem in learn_qs[:40]:
        scope_iso = mem.scope_key.upper() if len(mem.scope_key or "") == 3 and mem.scope_key.isalpha() else "GLB"
        _add(
            doc_key=f"agent_learning:{mem.id}",
            doc_type="agent_learning",
            country_iso3=scope_iso,
            title=f"Learned {mem.lesson_type.replace('_', ' ').title()} ({mem.agent_name})",
            content_en=f"[{mem.lesson_type} | scope={mem.scope_key} | conf={mem.confidence_score:.2f}] {mem.lesson_text}",
            metadata_json={"source_label": "ATLAS Self-Learning Memory", "lesson_type": mem.lesson_type},
            source_updated_at=mem.updated_at,
        )

    stats["by_type"] = dict(stats["by_type"])
    stats["store_total"] = RAGKnowledgeDocument.objects.count()
    return stats


_BILINGUAL_QUERY_EXPANSIONS: Dict[str, str] = {
    "تضخم": "inflation cpi prices",
    "التضخم": "inflation cpi prices",
    "ذهب": "gold carat 21k 24k",
    "الذهب": "gold carat 21k 24k",
    "بطالة": "unemployment jobs",
    "البطالة": "unemployment jobs",
    "دولار": "usd dollar fx currency",
    "الدولار": "usd dollar fx currency",
    "نفط": "oil brent crude energy",
    "النفط": "oil brent crude energy",
    "بترول": "oil brent crude energy",
    "قمح": "wheat grain food",
    "القمح": "wheat grain food",
    "نمو": "gdp growth economy",
    "النمو": "gdp growth economy",
    "فائدة": "interest rate central bank",
    "مصر": "egypt egy",
    "السعودية": "saudi arabia sau",
    "الامارات": "uae emirates are",
    "الإمارات": "uae emirates are",
    "المغرب": "morocco mar",
    "تركيا": "turkey turkiye tur",
    "تونس": "tunisia tun",
    "الاردن": "jordan jor",
    "الأردن": "jordan jor",
    "لبنان": "lebanon lbn",
    "السودان": "sudan sdn",
    "امريكا": "united states usa",
    "أمريكا": "united states usa",
    "الصين": "china chn",
}


def _expand_bilingual_query(query: str) -> str:
    raw = (query or "").strip()
    if not raw:
        return ""
    extras: List[str] = []
    for ar_tok, en_exp in _BILINGUAL_QUERY_EXPANSIONS.items():
        if ar_tok in raw:
            extras.append(en_exp)
    return f"{raw} {' '.join(extras)}".strip() if extras else raw


def search_living_rag(
    query: str,
    country_iso3: Optional[str] = None,
    doc_types: Optional[List[str]] = None,
    top_k: int = 5,
    extra_countries: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Memory-safe Hybrid BM25 + 384-d Cosine Search with Reciprocal Rank Fusion (RRF),
    bilingual Arabic->English query expansion, multi-country entity boost, and freshness decay.
    """
    from apps.platform_core.models import RAGKnowledgeDocument

    qs = RAGKnowledgeDocument.objects.all()
    if doc_types:
        qs = qs.filter(doc_type__in=doc_types)

    docs = list(qs.order_by("-indexed_at")[:1000])
    if not docs:
        return []

    expanded_q = _expand_bilingual_query(query)
    q_tokens = _tokenize(expanded_q)
    q_set = set(q_tokens)
    q_vec = compute_lightweight_384d(f"{expanded_q} {country_iso3 or ''} {' '.join(extra_countries or [])}")
    iso = (country_iso3 or "").strip().upper()
    extra_iso_set = {c.strip().upper() for c in (extra_countries or []) if c and len(c.strip()) == 3}
    now = timezone.now()

    # Corpus DF for BM25 IDF weights
    n_docs = len(docs)
    doc_tokens_list: List[List[str]] = []
    df: Counter = Counter()
    total_len = 0
    for d in docs:
        toks = _tokenize(f"{d.title} {d.country_iso3} {d.content_en} {d.content_ar}")
        doc_tokens_list.append(toks)
        total_len += len(toks)
        for t in set(toks):
            df[t] += 1
    avgdl = max(1.0, total_len / max(1, n_docs))
    k1, b = 1.5, 0.75

    bm25_scores: List[float] = []
    cos_scores: List[float] = []
    for d, toks in zip(docs, doc_tokens_list):
        tf_map = Counter(toks)
        dl = len(toks)
        bm25_raw = 0.0
        for qt in q_set:
            tf = tf_map.get(qt, 0)
            if tf > 0:
                idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
                bm25_raw += idf * ((tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / avgdl)))
        bm25_norm = bm25_raw / (bm25_raw + 3.0) if bm25_raw > 0 else 0.0
        bm25_scores.append(bm25_norm)

        emb = d.embedding_384d if isinstance(d.embedding_384d, list) and len(d.embedding_384d) == 384 else None
        cos_scores.append(max(0.0, _cosine_np(q_vec, emb)) if emb else 0.0)

    # Reciprocal Rank Fusion (RRF, k=30) ranks across BM25 and 384-d cosine similarity
    bm25_order = sorted(range(n_docs), key=lambda i: bm25_scores[i], reverse=True)
    cos_order = sorted(range(n_docs), key=lambda i: cos_scores[i], reverse=True)
    bm25_rank = {idx: r + 1 for r, idx in enumerate(bm25_order)}
    cos_rank = {idx: r + 1 for r, idx in enumerate(cos_order)}
    rrf_k = 30.0

    scored: List[Tuple[float, float, float, RAGKnowledgeDocument]] = []
    for i, d in enumerate(docs):
        bm25_norm = bm25_scores[i]
        cos = cos_scores[i]
        rrf_norm = ((1.0 / (rrf_k + bm25_rank[i])) + (1.0 / (rrf_k + cos_rank[i]))) * (rrf_k / 2.0)

        doc_iso = (d.country_iso3 or "").upper()
        if extra_iso_set and doc_iso in extra_iso_set:
            country_bonus = 0.22
        elif iso and doc_iso == iso:
            country_bonus = 0.16
        else:
            country_bonus = 0.0

        title_l = (d.title or "").lower()
        title_hits = sum(1 for qt in q_set if len(qt) >= 4 and qt in title_l)
        title_bonus = min(0.12, title_hits * 0.04)

        ref_ts = d.source_updated_at or d.indexed_at or now
        age_days = max(0.0, (now - ref_ts).total_seconds() / 86400.0)
        freshness_bonus = 0.08 * math.exp(-age_days / 14.0)
        lesson_bonus = 0.08 if d.doc_type == "agent_learning" else (0.06 if d.doc_type == "track_record_lesson" else 0.0)

        final_score = (0.42 * bm25_norm) + (0.28 * cos) + (0.24 * rrf_norm) + country_bonus + title_bonus + freshness_bonus + lesson_bonus
        if final_score >= 0.08:
            scored.append((final_score, bm25_norm, cos, d))

    scored.sort(key=lambda x: x[0], reverse=True)
    results: List[Dict[str, Any]] = []
    for score, bm25_s, cos_s, d in scored[: max(1, int(top_k))]:
        results.append({
            "doc_key": d.doc_key,
            "doc_type": d.doc_type,
            "country_iso3": d.country_iso3,
            "title": d.title,
            "content": d.content_en,
            "content_ar": d.content_ar,
            "source_label": (d.metadata_json or {}).get("source_label", d.doc_type),
            "score": round(score, 4),
            "bm25_score": round(bm25_s, 4),
            "cosine_score": round(cos_s, 4),
            "embedding_source": d.embedding_source,
            "updated_at": (d.source_updated_at or d.indexed_at).isoformat(),
        })
    return results
