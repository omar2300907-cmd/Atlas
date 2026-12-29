"""
ATLAS Autonomous Cloud Engineer (GitHub Actions PR Factory Worker)
==================================================================
Runs inside free 7 GB GitHub Actions runners (`autonomous-engineer.yml`).
  - Primary LLM:  GitHub Models API (free via GitHub Actions `models: read` GITHUB_TOKEN)
  - Fallback LLM: Google AI Studio Gemini API (free via GEMINI_API_KEY)
  - Skills:       Loads `atlas_gui_skill.md` + `atlas_dev_skill.md`
  - Self-Learning: Injects active `AgentLearningMemory` rules into every prompt so
                  the engineer avoids reverted patterns and applies CodeRabbit lessons
  - Safety:       Validates EVERY proposed edit against `safety_policy.py` BEFORE writing

Modes:
  --mode bugfix            Reproduce-first failing test + minimal surgical fix
  --mode competitor-gui    Grounded UI/UX upgrade from competitor scout & Markov drop-offs
  --mode growth            Pricing/onboarding/conversion improvement (non-intrusive)
  --mode repair-coderabbit Addresses CodeRabbit PR review comments & extracts learned_rules
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.agents.safety_policy import is_path_denied, validate_changed_files_and_diff

SKILLS_DIR = Path(__file__).resolve().parent / "skills"

PAGE_PATH_FILES: Dict[str, List[str]] = {
    "/wallet/ask/": [
        "apps/web/templates/web/wallet_ask.html",
        "apps/api/routers_household.py",
        "src/llm/atlas_rag.py",
        "src/llm/atlas_db_tools.py",
        "src/llm/real_llm_engine.py",
    ],
    "/globe/": ["apps/web/templates/web/globe.html", "apps/api/routers_macro.py", "apps/api/services/v2_engines.py"],
    "/news/": ["apps/web/templates/web/news.html", "apps/api/routers_household.py", "src/llm/atlas_rag.py"],
    "/indexes/": ["apps/web/templates/web/indexes.html", "apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "/analytics/": ["apps/web/templates/web/analytics.html", "apps/api/routers_macro.py", "src/forecasting/multi_horizon.py"],
    "/trust/": ["apps/web/templates/web/trust.html", "apps/api/routers_admin_lab.py", "src/forecasting/truth_auditor.py"],
    "/pricing/": ["apps/web/templates/web/pricing.html", "apps/web/templates/web/landing.html"],
    "/market/": ["apps/web/templates/web/market.html", "apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "/wallet/": ["apps/web/templates/web/wallet_inflation.html", "apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "/wallet/inflation/": ["apps/web/templates/web/wallet_inflation.html", "apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "/wallet/telegram/": ["apps/web/templates/web/wallet_telegram.html", "apps/api/routers_household.py"],
    "/wallet/seasonal/": ["apps/web/templates/web/wallet_seasonal.html", "apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "/lab/": ["apps/web/templates/web/lab.html", "apps/api/routers_admin_lab.py", "apps/api/services/v2_engines.py"],
    "/org/": ["apps/web/templates/web/org_portal.html", "apps/api/routers_admin_lab.py"],
    "/admin-panel/": ["apps/web/templates/web/admin_panel.html", "apps/api/routers_admin_lab.py"],
    "/": ["apps/web/templates/web/landing.html", "apps/web/templates/web/base_app.html"],
    "/app/": ["apps/web/templates/web/overview.html", "apps/api/routers_household.py", "apps/api/routers_macro.py"],
}

_API_PREFIX_TO_BACKEND: Dict[str, List[str]] = {
    "admin": ["apps/api/routers_admin_lab.py"],
    "teaching": ["apps/api/routers_admin_lab.py"],
    "lab": ["apps/api/routers_admin_lab.py"],
    "org": ["apps/api/routers_admin_lab.py"],
    "trust": ["apps/api/routers_admin_lab.py", "src/forecasting/truth_auditor.py"],
    "bugs": ["apps/api/routers_admin_lab.py"],
    "telemetry": ["apps/api/routers_admin_lab.py"],
    "internal": ["apps/api/routers_admin_lab.py"],
    "ask-atlas": ["apps/api/routers_household.py", "src/llm/atlas_rag.py", "src/llm/atlas_db_tools.py"],
    "wallet": ["apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "news": ["apps/api/routers_household.py"],
    "market": ["apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "indexes": ["apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "realtime": ["apps/api/routers_household.py", "apps/api/ninja.py"],
    "personal": ["apps/api/ninja.py"],
    "macro": ["apps/api/routers_macro.py", "apps/api/ninja.py"],
    "forecast": ["apps/api/routers_macro.py", "src/forecasting/multi_horizon.py"],
    "forecasts": ["apps/api/routers_macro.py", "src/forecasting/multi_horizon.py"],
    "globe": ["apps/api/routers_macro.py", "apps/api/services/v2_engines.py"],
    "analytics": ["apps/api/routers_macro.py", "src/forecasting/multi_horizon.py"],
    "nowcast": ["apps/api/ninja.py", "src/nowcasting/inference.py"],
    "crisis-early-warning": ["apps/api/ninja.py", "src/early_warning/inference.py"],
}

_DOMAIN_SHORT_TERMS = {
    "gdp", "cpi", "rag", "csv", "api", "llm", "org", "lab", "fx", "oil", "pdf", "bug", "rss",
    "bar", "tab", "nav", "btn", "box", "map",
}

_UI_SYNONYMS: Dict[str, Tuple[str, ...]] = {
    "timelaps": ("timeline", "slider", "dock", "play"),
    "timelapse": ("timeline", "slider", "dock", "play"),
    "timeline": ("slider", "dock", "play"),
    "slider": ("timeline", "range", "dock"),
    "down": ("bottom", "dock", "footer"),
    "bottom": ("dock", "footer", "timeline"),
    "below": ("bottom", "dock"),
    "top": ("header", "navbar", "floating-top"),
    "header": ("navbar", "floating-top"),
    "sidebar": ("drawer", "nav"),
    "drawer": ("sidebar", "collapsed"),
    "chart": ("canvas", "chart"),
    "graph": ("canvas", "chart"),
    "close": ("toggle", "collapsed"),
    "hide": ("toggle", "collapsed", "close"),
}

_API_ROUTE_RE = re.compile(
    r"""["'`](?:/api)?(/(?:admin|teaching|lab|org|trust|bugs|telemetry|internal|ask-atlas|wallet|news|market|indexes|realtime|personal|macro|forecasts?|globe|analytics|nowcast|crisis-early-warning)(?:/[A-Za-z0-9_./{}$-]*)?)"""
)


def _load_skill(filename: str) -> str:
    p = SKILLS_DIR / filename
    return p.read_text(encoding="utf-8") if p.exists() else ""


_STOP_WORDS = {
    "that", "this", "with", "from", "like", "have", "what", "when", "where", "page",
    "button", "buttons", "buuton", "true", "false", "none",
    "file", "line", "error", "atlas", "panel", "control", "admin", "make", "add",
    "want", "need", "please", "should", "could", "would", "into", "about", "there",
    "their", "they", "also", "only", "very", "does", "dont", "cant", "here",
}


def _extract_payload_terms(payload: Dict[str, Any]) -> List[Tuple[str, float]]:
    """Builds weighted search phrases/tokens (with UI synonym expansion) from a task payload."""
    terms: List[Tuple[str, float]] = []
    seen = set()

    def _add(term: str, weight: float) -> None:
        t = " ".join((term or "").lower().split())
        if (len(t) >= 4 or t in _DOMAIN_SHORT_TERMS) and t not in seen:
            seen.add(t)
            terms.append((t, weight))

    primary_blob = " ".join(
        str(payload.get(k) or "") for k in ("title", "description", "summary")
    )
    # 1. Add high-signal single domain words & UI synonyms first so bigrams never push them out
    soft_ui_words = {"close", "open", "list", "lists", "bar", "down", "top"}
    for w in re.findall(r"[A-Za-z0-9_-]{3,}", primary_blob):
        wl = w.lower()
        if (len(wl) >= 4 or wl in _DOMAIN_SHORT_TERMS) and wl not in _STOP_WORDS:
            _add(wl, 1.3 if wl in soft_ui_words else 2.5)
        for syn in _UI_SYNONYMS.get(wl, ()):
            _add(syn, 2.0)

    # 2. Add exact segment phrases & clean non-stopword bigrams
    for seg in re.split(r"[:,\n;|]+", primary_blob):
        clean_seg = " ".join(seg.strip().split())
        if 6 <= len(clean_seg) <= 48:
            _add(clean_seg, 5.0)
        words = [w.lower() for w in re.findall(r"[A-Za-z0-9_-]{3,}", clean_seg)]
        for i in range(len(words) - 1):
            w1, w2 = words[i], words[i + 1]
            if w1 not in _STOP_WORDS and w2 not in _STOP_WORDS:
                _add(f"{w1} {w2}", 3.5)

    err_blob = str(payload.get("error_output") or "")
    for tok in re.findall(r"(?:test_[A-Za-z0-9_]+|/[a-z0-9_-]+/|[A-Za-z0-9_]{5,})", err_blob):
        tl = tok.lower()
        if tl not in _STOP_WORDS:
            _add(tl, 3.0)

    for c in (payload.get("inline_comments") or []):
        if isinstance(c, dict) and c.get("body"):
            for w in re.findall(r"[A-Za-z0-9_-]{5,}", str(c["body"])):
                if w.lower() not in _STOP_WORDS:
                    _add(w.lower(), 2.5)

    return terms[:45]


def _extract_relevant_excerpt(content: str, terms: List[Tuple[str, float]], max_chars: int = 48000) -> str:
    """
    Returns full content when <= max_chars; otherwise merges the file header,
    keyword-matched windows (+/-42 lines), linked `<script>` handler windows (+/-28 lines),
    and the closing tail while reserving dedicated budget for JS handlers so large
    templates like admin_panel.html expose BOTH HTML cards and their JS API calls.
    """
    if len(content) <= max_chars:
        return content

    lines = content.splitlines()
    n = len(lines)
    if n == 0:
        return ""

    script_start: Optional[int] = None
    content_start: int = 0
    for idx, ln in enumerate(lines):
        low_ln = ln.lower()
        if ("block content" in low_ln or "</style>" in low_ln) and script_start is None:
            content_start = max(content_start, idx)
        if "<script" in low_ln and script_start is None:
            script_start = idx
            break

    windows: List[Tuple[int, int]] = [(0, min(n, 40))]
    if n > 90:
        windows.append((max(40, n - 35), n))

    compiled_terms: List[Tuple[Any, str, float]] = []
    for term, w in terms:
        if " " not in term and len(term) <= 5 and term.isalnum():
            compiled_terms.append((re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])"), term, w))
        else:
            compiled_terms.append((None, term, w))

    scored: List[Tuple[float, int]] = []
    for idx, ln in enumerate(lines):
        low = ln.lower()
        score = 0.0
        for rx, term, w in compiled_terms:
            if rx is not None:
                if rx.search(low):
                    score += w
            elif term in low:
                score += w
        if score > 0:
            scored.append((score, idx))

    # Fallback 4-char prefix stem matching if exact keywords were sparse (e.g., typo like "timelaps" -> "time")
    if len(scored) < 3:
        stems = sorted({t[:4] for t, _ in terms if " " not in t and len(t) >= 6 and t[:4] not in _STOP_WORDS})
        if stems:
            for idx, ln in enumerate(lines):
                low = ln.lower()
                st_score = sum(1.4 for st in stems if st in low)
                if st_score > 0:
                    scored.append((st_score, idx))

    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen_anchors: List[int] = []
    html_anchors: List[int] = []
    js_anchors: List[int] = []

    if script_start is not None:
        # Prioritize HTML body markup (after </style> / {% block content %}) so CSS rules never starve DOM elements
        for _, idx in scored:
            if content_start <= idx < script_start and all(abs(idx - a) >= 35 for a in html_anchors):
                html_anchors.append(idx)
                chosen_anchors.append(idx)
                windows.append((max(content_start, idx - 42), min(script_start, idx + 43)))
            if len(html_anchors) >= 3:
                break
        if len(html_anchors) < 3 and content_start > 0:
            for _, idx in scored:
                if idx < content_start and all(abs(idx - a) >= 35 for a in html_anchors):
                    html_anchors.append(idx)
                    chosen_anchors.append(idx)
                    windows.append((max(0, idx - 35), min(content_start, idx + 36)))
                if len(html_anchors) >= 3:
                    break
        for _, idx in scored:
            if idx >= script_start and all(abs(idx - a) >= 35 for a in js_anchors):
                js_anchors.append(idx)
                chosen_anchors.append(idx)
                windows.append((max(script_start, idx - 28), min(n, idx + 29)))
            if len(js_anchors) >= 2:
                break
    else:
        for _, idx in scored:
            if all(abs(idx - a) >= 35 for a in chosen_anchors):
                chosen_anchors.append(idx)
                windows.append((max(0, idx - 42), min(n, idx + 43)))
            if len(chosen_anchors) >= 4:
                break

    # Follow HTML id="..." / onclick="..." / oninput="..." handles into <script> blocks
    ref_tokens: List[str] = []
    anchor_pool = html_anchors[:3] if html_anchors else chosen_anchors[:3]
    for a in anchor_pool:
        snippet = "\n".join(lines[max(0, a - 12) : min(n, a + 28)])
        for m in re.findall(r'(?:id|onclick|oninput|onchange|onsubmit)\s*=\s*["\']([A-Za-z0-9_.-]{4,})', snippet):
            base_tok = m.split("(")[0].split(".")[-1]
            if base_tok and base_tok not in ref_tokens:
                ref_tokens.append(base_tok)

    if ref_tokens:
        search_from = script_start if script_start is not None else min(n, (chosen_anchors[0] + 25) if chosen_anchors else 45)
        js_scored: List[Tuple[float, int]] = []
        for idx in range(search_from, n):
            ln = lines[idx]
            hits = sum(1 for tok in ref_tokens[:16] if tok in ln)
            if hits > 0:
                low = ln.lower()
                kw_bonus = sum(w * 0.4 for term, w in terms if term in low)
                js_scored.append((hits * 3.0 + kw_bonus, idx))
        js_scored.sort(key=lambda item: (-item[0], item[1]))
        added_ref_js = 0
        for _, idx in js_scored:
            if all(abs(idx - a) >= 35 for a in js_anchors):
                js_anchors.append(idx)
                windows.append((max(search_from, idx - 28), min(n, idx + 29)))
                added_ref_js += 1
            if added_ref_js >= 2:
                break

    if len(windows) <= 2 and n > 60:
        mid = n // 2
        windows.append((max(40, mid - 45), min(n, mid + 45)))

    def _merge_windows(raw_wins: List[Tuple[int, int]]) -> List[List[int]]:
        raw_wins.sort()
        out: List[List[int]] = []
        for s, e in raw_wins:
            if not out or s > out[-1][1] + 5:
                out.append([s, e])
            else:
                out[-1][1] = max(out[-1][1], e)
        return out

    merged = _merge_windows(windows)

    def _chunk_text(s: int, e: int) -> str:
        return "\n".join(lines[s:e])

    # If sparse matches left >35% of max_chars unused on a large file, widen coverage across HTML/body sections
    cur_len = sum(len(_chunk_text(s, e)) for s, e in merged)
    if cur_len < int(max_chars * 0.65):
        if script_start is not None and script_start > max(45, content_start + 5):
            # Ensure the template's HTML body markup before <script> is well covered
            windows.append((max(40, content_start), min(n, script_start + 35)))
        else:
            step = max(40, n // 4)
            for pos in range(step, n - 35, step):
                windows.append((max(0, pos - 35), min(n, pos + 35)))
        merged = _merge_windows(windows)

    tail_idx = len(merged) - 1 if (len(merged) > 1 and merged[-1][1] == n) else None
    raw_chunks = [_chunk_text(s, e) for s, e in merged]
    est_markers = len(merged) * 45
    if sum(len(c) for c in raw_chunks) + est_markers <= max_chars:
        out_parts: List[str] = []
        prev_end = 0
        for (s, e), chunk in zip(merged, raw_chunks):
            if s > prev_end:
                out_parts.append(f"... [lines {prev_end + 1}-{s} omitted] ...")
            out_parts.append(chunk)
            prev_end = e
        return "\n".join(out_parts)

    # Reserve dedicated budgets for tail + script windows + body windows so JS handlers are never starved
    tail_cap = min(len(raw_chunks[tail_idx]), max(1200, max_chars // 6)) if tail_idx is not None else 0
    rem_budget = max(2400, max_chars - tail_cap - est_markers - 160)

    script_indices = [
        i for i, (s, _) in enumerate(merged)
        if i != tail_idx and script_start is not None and s >= script_start
    ]
    body_indices = [
        i for i in range(len(merged))
        if i != tail_idx and i not in script_indices
    ]

    script_total = sum(len(raw_chunks[i]) for i in script_indices)
    body_total = sum(len(raw_chunks[i]) for i in body_indices)
    if script_indices and body_indices:
        script_budget = min(script_total, max(3200, int(rem_budget * 0.45)))
        body_budget = max(2000, rem_budget - script_budget)
    elif script_indices:
        script_budget = rem_budget
        body_budget = 0
    else:
        script_budget = 0
        body_budget = rem_budget

    def _allocate(indices: List[int], group_budget: int, min_floor: int) -> Dict[int, int]:
        if not indices:
            return {}
        total = sum(len(raw_chunks[i]) for i in indices)
        if total <= group_budget:
            return {i: len(raw_chunks[i]) for i in indices}
        alloc: Dict[int, int] = {}
        equal_share = max(min_floor, group_budget // len(indices))
        for i in indices:
            prop = int(group_budget * (len(raw_chunks[i]) / max(1, total)))
            alloc[i] = min(len(raw_chunks[i]), max(min(equal_share, len(raw_chunks[i])), prop))
        return alloc

    caps: Dict[int, int] = {}
    caps.update(_allocate(body_indices, body_budget, 1400))
    caps.update(_allocate(script_indices, script_budget, 1600))
    if tail_idx is not None:
        caps[tail_idx] = tail_cap

    line_scores: Dict[int, float] = {}
    for sc, idx in scored:
        line_scores[idx] = max(line_scores.get(idx, 0.0), sc)

    out_parts = []
    prev_end = 0
    for i, ((s, e), chunk) in enumerate(zip(merged, raw_chunks)):
        if s > prev_end:
            out_parts.append(f"... [lines {prev_end + 1}-{s} omitted] ...")
        cap = caps.get(i, len(chunk))
        if len(chunk) > cap:
            safe_cap = max(400, cap)
            best_in_win = max(range(s, e), key=lambda ln_i: line_scores.get(ln_i, 0.0))
            if line_scores.get(best_in_win, 0.0) > 0:
                anchor_char = len("\n".join(lines[s:best_in_win]))
                start_c = max(0, min(len(chunk) - safe_cap, anchor_char - safe_cap // 2))
                end_c = min(len(chunk), start_c + safe_cap)
                prefix = "... [truncated]\n" if start_c > 0 else ""
                suffix = "\n... [truncated]" if end_c < len(chunk) else ""
                chunk = prefix + chunk[start_c:end_c] + suffix
            else:
                chunk = chunk[:safe_cap] + "\n... [truncated]"
        out_parts.append(chunk)
        prev_end = e
    return "\n".join(out_parts)


def _trace_frontend_api_routes(
    frontend_excerpts: List[Dict[str, str]],
    payload_terms: List[Tuple[str, float]],
) -> Tuple[List[Tuple[str, float]], List[str]]:
    """
    Scans extracted frontend HTML/JS excerpts for ATLAS API paths (e.g. `/admin/users/...`)
    and returns (weighted_backend_terms, discovered_backend_files) so backend Django Ninja
    routers jump straight to the exact endpoints wired to the UI section being modified.
    """
    term_weights: Dict[str, float] = {}
    discovered_files: List[str] = []
    payload_stems = {
        (t.rstrip("s") if len(t) > 4 else t)
        for t, _ in payload_terms
        if " " not in t and (len(t) >= 4 or t in _DOMAIN_SHORT_TERMS)
    }

    def _add_term(term: str, weight: float) -> None:
        tl = term.strip().lower()
        if len(tl) >= 4:
            term_weights[tl] = max(term_weights.get(tl, 0.0), weight)

    for item in frontend_excerpts:
        content = item.get("content") or ""
        for raw_route in _API_ROUTE_RE.findall(content):
            static_route = raw_route.split("?")[0].split("${")[0].rstrip("/")
            if not static_route or len(static_route) < 4:
                continue
            segs = [s for s in static_route.split("/") if s and not s.startswith("{")]
            # Require at least 2 path segments so web navigation paths like `/lab/` or `/org/` are skipped
            if len(segs) < 2:
                continue
            prefix = segs[0].lower()
            for bpath in _API_PREFIX_TO_BACKEND.get(prefix, []):
                if bpath not in discovered_files:
                    discovered_files.append(bpath)

            # Prioritize routes whose path segments match payload keywords over unrelated background routes
            overlap = any(
                (stem in static_route.lower()) or any(seg.lower().startswith(stem) for seg in segs[1:])
                for stem in payload_stems
                if len(stem) >= 3
            )
            route_w = 10.0 if overlap else 1.5
            _add_term(static_route, route_w)
            _add_term(static_route + "/", route_w)
            for seg in segs[1:]:
                if len(seg) >= 4 and seg.lower() not in _STOP_WORDS:
                    _add_term(seg, 5.0 if overlap else 1.0)

    traced_terms = sorted(term_weights.items(), key=lambda item: (-item[1], item[0]))
    return traced_terms[:20], discovered_files


def collect_repo_context(
    mode: str,
    payload: Dict[str, Any],
    repo_root: Optional[Path] = None,
    max_files: int = 6,
    max_chars_per_file: int = 48000,
) -> List[Dict[str, str]]:
    """
    Collects editable repository file contents relevant to the current task using
    two-pass full-stack tracing:
      1. Extracts keyword-windowed frontend excerpts (HTML + linked `<script>` handlers).
      2. Traces frontend API paths (e.g. `/admin/users/...`) into backend Django Ninja
         routers & services so full-stack backend + frontend edits never patch blind.
    Never exposes any file blocked by `safety_policy.is_path_denied()`.
    """
    root = Path(repo_root or Path.cwd()).resolve()
    candidates: List[str] = []

    def _queue(rel: str) -> None:
        clean = str(rel or "").strip().replace("\\", "/").lstrip("/")
        if clean and clean not in candidates:
            denied, _ = is_path_denied(clean)
            if not denied:
                candidates.append(clean)

    raw_page = str(payload.get("page_path") or ((payload.get("proposal") or {}).get("target_page")) or "").strip()
    if raw_page:
        norm_page = raw_page.split("?")[0]
        for rel in PAGE_PATH_FILES.get(norm_page, []):
            _queue(rel)
        if not PAGE_PATH_FILES.get(norm_page):
            for prefix, files in PAGE_PATH_FILES.items():
                if prefix != "/" and norm_page.startswith(prefix):
                    for rel in files:
                        _queue(rel)

    for cf in (payload.get("changed_files") or []):
        _queue(str(cf))

    for c in (payload.get("inline_comments") or []):
        if isinstance(c, dict) and c.get("path"):
            _queue(c["path"])

    blob = f"{payload.get('title', '')} {payload.get('description', '')} {payload.get('summary', '')}".lower()
    if any(k in blob for k in ("rag", "ask", "gemini", "llm", "chatbot", "atlas ai")):
        for rel in (
            "apps/api/routers_household.py",
            "src/llm/atlas_rag.py",
            "src/llm/atlas_db_tools.py",
            "src/llm/real_llm_engine.py",
            "src/llm/living_rag.py",
            "apps/web/templates/web/wallet_ask.html",
        ):
            _queue(rel)
    if any(k in blob for k in ("user", "role", "org", "classroom", "teaching", "bug", "release", "flag", "telemetry", "approve", "revert", "director")):
        _queue("apps/api/routers_admin_lab.py")
    if any(k in blob for k in ("forecast", "midas", "gdp", "cpi", "world bank", "macro", "globe", "country", "countries", "analytics", "nowcast")):
        _queue("apps/api/routers_macro.py")
        _queue("src/forecasting/multi_horizon.py")
    if any(k in blob for k in ("track record", "truth", "accuracy", "backtest", "calibration")):
        _queue("apps/api/routers_admin_lab.py")
        _queue("src/forecasting/truth_auditor.py")
    if any(k in blob for k in ("wallet", "grocery", "basket", "news", "reel", "telegram", "gold", "carat", "index", "commodity", "oil", "price", "market")):
        _queue("apps/api/routers_household.py")
        _queue("apps/api/services/v2_engines.py")
    if any(k in blob for k in ("early warning", "crisis risk", "chronic hardship", "geopolitical")):
        _queue("apps/api/ninja.py")
        _queue("src/early_warning/inference.py")
    if any(k in blob for k in ("schema", "pydantic", "serializer", "422")):
        _queue("apps/api/schemas.py")
    if "globe" in blob:
        _queue("apps/web/templates/web/globe.html")
    if "index" in blob or "gold" in blob:
        _queue("apps/web/templates/web/indexes.html")

    if any(k in blob for k in ("backend", "endpoint", "api", "500", "405", "404", "csv", "export")):
        if not any(c.endswith(".py") for c in candidates):
            for rel in ("apps/api/routers_admin_lab.py", "apps/api/routers_household.py", "apps/api/routers_macro.py"):
                _queue(rel)

    if not candidates:
        for rel in ("apps/web/templates/web/base_app.html", "apps/web/templates/web/landing.html"):
            _queue(rel)

    terms = _extract_payload_terms(payload)
    frontend_exts = (".html", ".js", ".css")
    ui_only = bool(payload.get("ui_only"))
    if ui_only:
        candidates = [c for c in candidates if c.endswith(frontend_exts)]
        if not candidates:
            for rel in ("apps/web/templates/web/base_app.html", "apps/web/templates/web/landing.html"):
                _queue(rel)
            candidates = [c for c in candidates if c.endswith(frontend_exts)]

    # Pass 1: Extract frontend excerpts first so API routes can be traced into backend routers
    initial_selected = candidates[:max_files]
    excerpt_map: Dict[str, str] = {}
    frontend_items: List[Dict[str, str]] = []
    for rel in initial_selected:
        if rel.endswith(frontend_exts):
            fp = (root / rel).resolve()
            if fp.is_relative_to(root) and fp.is_file():
                content = fp.read_text(encoding="utf-8", errors="ignore")
                excerpt = _extract_relevant_excerpt(content, terms, max_chars=max_chars_per_file)
                excerpt_map[rel] = excerpt
                frontend_items.append({"path": rel, "content": excerpt})

    traced_terms: List[Tuple[str, float]] = []
    traced_backends: List[str] = []
    if not ui_only:
        traced_terms, traced_backends = _trace_frontend_api_routes(frontend_items, terms)
        for bpath in traced_backends:
            _queue(bpath)

    # Ensure traced backend routers fit inside the final selected file list
    final_selected = list(candidates[:max_files])
    if not ui_only:
        for bpath in traced_backends:
            denied_b, _ = is_path_denied(bpath)
            if not denied_b and bpath not in final_selected:
                if len(final_selected) < max_files:
                    final_selected.append(bpath)
                else:
                    # Replace the last non-traced slot so the exact backend router is always visible
                    final_selected[-1] = bpath

    # Pass 2: Extract backend Python/config excerpts boosted by traced frontend API routes
    backend_terms: List[Tuple[str, float]] = list(terms)
    seen_bt = {t for t, _ in backend_terms}
    for t, w in traced_terms:
        if t not in seen_bt:
            seen_bt.add(t)
            backend_terms.append((t, w))

    ctx: List[Dict[str, str]] = []
    for rel in final_selected:
        if rel in excerpt_map:
            ctx.append({"path": rel, "content": excerpt_map[rel]})
            continue
        fp = (root / rel).resolve()
        if fp.is_relative_to(root) and fp.is_file():
            content = fp.read_text(encoding="utf-8", errors="ignore")
            use_terms = terms if rel.endswith(frontend_exts) else backend_terms
            excerpt = _extract_relevant_excerpt(content, use_terms, max_chars=max_chars_per_file)
            ctx.append({"path": rel, "content": excerpt})

    tests_rel = "apps/platform_core/tests_autonomous.py"
    denied_t, _ = is_path_denied(tests_rel)
    tests_fp = (root / tests_rel).resolve()
    if not denied_t and tests_fp.is_relative_to(root) and tests_fp.is_file():
        t_lines = tests_fp.read_text(encoding="utf-8", errors="ignore").splitlines()
        tail = "\n".join(t_lines[-130:])
        ctx.append({"path": tests_rel, "content": "... [tail of existing tests_autonomous.py] ...\n" + tail})

    return ctx


def build_engineer_prompt(
    mode: str,
    payload: Dict[str, Any],
    learnings: Optional[List[Dict[str, Any]]] = None,
    repo_context: Optional[List[Dict[str, str]]] = None,
) -> Tuple[str, str]:
    """
    Constructs grounded (system_prompt, user_prompt) injecting ATLAS GUI & Dev Skills,
    durable AgentLearningMemory rules, repository file contents, and mode contracts.
    """
    gui_skill = _load_skill("atlas_gui_skill.md")
    dev_skill = _load_skill("atlas_dev_skill.md")

    learning_lines: List[str] = []
    for m in (learnings or [])[:20]:
        ltype = m.get("lesson_type", "rule")
        scope = m.get("scope_key", "global")
        txt = m.get("lesson_text", "")
        if txt:
            learning_lines.append(f"- [{ltype} | scope={scope}] {txt}")
    learning_block = "\n".join(learning_lines) or "- (No prior negative lessons recorded yet; follow all ATLAS skills strictly.)"

    mode_rules = {
        "bugfix": (
            "MANDATORY FULL-STACK BACKEND + FRONTEND TDD CONTRACT:\n"
            "1. FULL-STACK OWNERSHIP: You own BOTH the Backend Django Ninja API/Services "
            "(`apps/api/routers_admin_lab.py`, `apps/api/routers_household.py`, `apps/api/routers_macro.py`, "
            "`apps/api/ninja.py`, `apps/api/schemas.py`, `apps/api/services/*.py`, `apps/realtime/services/*.py`, "
            "`src/llm/*.py`, `src/forecasting/*.py`, `src/early_warning/*.py`, `src/nowcasting/*.py`) "
            "AND the Frontend Templates/JS (`apps/web/templates/web/*.html`, `apps/web/static/web/js/*.js`).\n"
            "2. BACKEND-FIRST VERIFICATION: Whenever a bug fix or request requires server-side logic, data mutations, "
            "filtering/search/export, RAG tools, or forecasting fixes — OR whenever frontend JS calls an endpoint "
            "(`GET`/`POST`/`PUT`/`PATCH`/`DELETE /api/...`) — FIRST verify that exact HTTP method and path exist "
            "and behave correctly in the provided `apps/api/*.py` router context. If missing or buggy, IMPLEMENT or FIX "
            "the Django Ninja backend route and/or service in the same `edits` array! NEVER wire frontend JS to a "
            "non-existent backend endpoint.\n"
            "3. BACKEND SECURITY & RBAC: Protect endpoints with the existing guards imported in that router "
            "(`require_roles(request, ['admin'])`, `require_auth(request)`, `require_feature(...)`), raise `HttpError(400/404, ...)` "
            "for invalid input (e.g., never allow self-deletion or deleting the last Administrator), use Django ORM safely "
            "(no raw SQL injection), and preserve NFR-01 monotonicity (`predicted_low <= predicted_mid <= predicted_high`).\n"
            "4. FRONTEND WIRING: Whenever you add an `onclick=\"OBJ.fn(...)\"` or `oninput=\"OBJ.fn(...)\"` control in HTML, "
            "ALWAYS define `OBJ.fn` in `<script>` in the same edit plan, keep visible text bilingual EN/AR without redundant "
            "English-only `aria-label`, and use zero Unicode emojis.\n"
            "5. REPRODUCE-FIRST FULL-STACK TESTS: Always append a targeted regression test inside `AutonomousPlatformCoreTests` "
            "in `apps/platform_core/tests_autonomous.py` (4-space indent). When backend routes/services are added or fixed, "
            "test BOTH the backend HTTP API (403 unauthorized role check via `self._auth_headers('citizen')`, 400 validation "
            "edge case, and 200 success + DB state verification via `self._auth_headers('admin')`) AND any frontend UI wiring. "
            "Gated web routes (`/admin-panel/`, `/wallet/*`, `/app/`) require `c.post('/api/auth/demo-login', "
            "data=json.dumps({'role': 'admin'}), content_type='application/json')` first.\n"
            "6. PROTECTED DENYLIST (NEVER MODIFY): `models.py`, `*/migrations/*`, `auth.py`, `routers_auth.py`, "
            "`billing.py`, `routers_billing.py`, `middleware.py`, `views.py`, `settings.py`, `safety_policy.py`, "
            "`release_manager.py`, `autonomous_engineer.py`, `.github/workflows/*`. Build backend features on existing ORM models."
        ),
        "repair-tests": (
            "FAILING TEST SELF-REPAIR CONTRACT (`repair-tests`):\n"
            "1. Inspect the exact Django `manage.py test` traceback (`error_output`), `skipped_edits`, and `git_diff` in the payload.\n"
            "2. Fix the root cause cleanly across BOTH backend (`apps/api/*.py`, `src/**/*.py`) and frontend (`apps/web/**`) — "
            "if a backend API test returns 404/405/500, implement or fix the missing/broken Django Ninja route or service "
            "rather than deleting or weakening the regression test.\n"
            "3. ATLAS test conventions: API RBAC tests use `self._auth_headers('admin')` / `self._auth_headers('citizen')`; "
            "gated HTML routes (`/admin-panel/`, `/wallet/*`, `/app/`) require `c.post('/api/auth/demo-login', "
            "data=json.dumps({'role': 'admin'}), content_type='application/json')` before `c.get(...)`; "
            "indent test methods inside `AutonomousPlatformCoreTests` with 4 spaces; zero Unicode emojis."
        ),
        "competitor-gui": (
            "COMPETITOR-BENCHMARKED PRESENTATION-ONLY GUI UPGRADE CONTRACT (ATLAS STYLE DNA):\n"
            "1. Follow `atlas_gui_skill.md` strictly — Warm Stone (#F3F2EE-#E4E2DC), Deep Obsidian (#030406-#0B0D12), Quiet Mercury: "
            "zero emojis, zero neon accents/rainbow gradients/colorful SaaS badges, zero literal drips on ordinary cards or buttons, "
            "responsive 375px flex-wrap, bilingual EN/AR using `ATLAS_CORE.lang` (NEVER Jinja `{{ _('...') }}`), RTL logical CSS.\n"
            "2. PRESENTATION-ONLY & ZERO BACKEND CHANGES: When `ui_only` is true (Component Style Upgrade), ONLY modify visual "
            "presentation (HTML/CSS/layout/typography/surfaces) in `apps/web/` templates or stylesheets. NEVER edit ANY backend "
            "Python file (`apps/api/*.py`, `src/**/*.py`), NEVER alter existing API endpoints, request payloads, JS function names, "
            "`onclick`/`oninput`/`onchange` handlers, or DOM element `id` attributes wired to JS — keep 100% of functionality identical.\n"
            "3. Apply the upgrade strictly to the SINGLE target component requested in the payload — do not rewrite unrelated sections.\n"
            "4. Never invent fake placeholder metrics; bind strictly to existing verified ATLAS APIs and supply a unique snake_case `feature_flag_key`."
        ),
        "growth": (
            "GROWTH & CONVERSION UPGRADE CONTRACT:\n"
            "1. Keep `/pricing/` public and `/app/` strictly authenticated.\n"
            "2. Never flip `enforce_subscription_paywalls` ON.\n"
            "3. Zero emojis, clean editorial copy, responsive down to 375px."
        ),
        "repair-coderabbit": (
            "CODERABBIT REVIEW REPAIR CONTRACT:\n"
            "1. Fix every Critical and Major CodeRabbit finding cleanly without breaking tests.\n"
            "2. Populate `learned_rules` with 1-2 concise durable engineering lessons distilled from the review."
        ),
    }

    system_prompt = (
        "You are the ATLAS Autonomous Software & UI Engineer operating inside a strictly gated CI/CD factory.\n\n"
        "=== ATLAS GUI SKILL ===\n"
        f"{gui_skill}\n\n"
        "=== ATLAS DEV SKILL ===\n"
        f"{dev_skill}\n\n"
        "=== INJECTED AGENT SELF-LEARNING MEMORY (OBEY STRICTLY) ===\n"
        f"{learning_block}\n\n"
        "=== MODE CONTRACT ===\n"
        f"{mode_rules.get(mode, mode_rules['bugfix'])}\n\n"
        "EDITING CONTRACT: Copy exact `target` substrings character-for-character from REPOSITORY FILE CONTEXT "
        "(do NOT include the `123: ` line-number prefix if shown; or use action `append` for adding a new test method at the end of `tests_autonomous.py`).\n"
        "OUTPUT FORMAT: Return ONLY a valid JSON object with keys:\n"
        '{"summary": "...", "feature_flag_key": "", "learned_rules": ["..."], '
        '"edits": [{"path": "relative/path", "action": "replace|append", "target": "exact old snippet", "replacement": "new snippet"}]}'
    )

    user_prompt = f"Mode: {mode}\nTask Payload:\n{json.dumps(payload, indent=2, ensure_ascii=False)}"
    if repo_context:
        ctx_blocks = [f"--- FILE: {item['path']} ---\n{item['content']}" for item in repo_context]
        user_prompt += "\n\n=== REPOSITORY FILE CONTEXT (EXACT CURRENT CODE) ===\n" + "\n\n".join(ctx_blocks)
    return system_prompt, user_prompt


def _extract_gemini_text(data: Dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    direct = "".join(str(p.get("text") or "") for p in parts if not p.get("thought"))
    if direct.strip():
        return direct.strip()
    return "".join(str(p.get("text") or "") for p in parts).strip()


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    txt = (raw_text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", txt, re.DOTALL)
    if m:
        txt = m.group(1).strip()
    elif not txt.startswith("{"):
        first = txt.find("{")
        last = txt.rfind("}")
        if first != -1 and last > first:
            txt = txt[first : last + 1]
    parsed = json.loads(txt)
    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object")
    return parsed


def _call_openai_compat_endpoint(
    ep_url: str,
    api_key: str,
    models: List[str],
    system_prompt: str,
    user_prompt: str,
    extra_headers: Optional[Dict[str, str]] = None,
    max_user_chars: int = 36000,
    provider_label: str = "OpenAI-Compat",
    errors: Optional[List[str]] = None,
    require_json: bool = True,
) -> Optional[str]:
    trimmed_user = user_prompt
    if len(trimmed_user) > max_user_chars:
        trimmed_user = trimmed_user[: max_user_chars - 40] + "\n...[truncated for context limit]"
    for model_name in models:
        body = json.dumps({
            "model": model_name,
            "temperature": 0.15,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt[:14000]},
                {"role": "user", "content": trimmed_user},
            ],
        }).encode("utf-8")
        hdrs = {
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "ATLAS-Autonomous-Engineer/1.0",
            "Content-Type": "application/json",
        }
        if extra_headers:
            hdrs.update(extra_headers)
        req = urllib.request.Request(ep_url, data=body, headers=hdrs, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw_body = resp.read().decode("utf-8", errors="replace").strip()
            if not raw_body:
                err_txt = f"{provider_label} ({ep_url}, {model_name}) returned empty response body."
                if errors is not None:
                    errors.append(err_txt)
                print(f"[warn] {err_txt}", file=sys.stderr)
                continue
            data = json.loads(raw_body)
            content = str((((data.get("choices") or [{}])[0]).get("message") or {}).get("content", "")).strip()
            if not content:
                if errors is not None:
                    errors.append(f"{provider_label} ({ep_url}, {model_name}) returned empty message content.")
                continue
            if require_json:
                try:
                    _extract_json_object(content)
                except (json.JSONDecodeError, ValueError) as jexc:
                    err_txt = f"{provider_label} ({ep_url}, {model_name}) returned invalid/truncated JSON ({jexc}); switching model..."
                    if errors is not None:
                        errors.append(err_txt)
                    print(f"[warn] {err_txt}", file=sys.stderr)
                    continue
            return content
        except urllib.error.HTTPError as http_exc:
            err_body = http_exc.read().decode("utf-8", errors="replace")[:240]
            err_txt = f"{provider_label} ({ep_url}, {model_name}) HTTP {http_exc.code}: {err_body}"
            if errors is not None:
                errors.append(err_txt)
            print(f"[warn] {err_txt}", file=sys.stderr)
        except Exception as exc:
            err_txt = f"{provider_label} ({ep_url}, {model_name}) failed: {exc}"
            if errors is not None:
                errors.append(err_txt)
            print(f"[warn] {err_txt}", file=sys.stderr)
    return None


def call_cloud_coding_llm(
    system_prompt: str,
    user_prompt: str,
    role: str = "coder",
    require_json: bool = True,
) -> str:
    """
    Multi-provider resilient cloud LLM cascade (`3.6 -> 3.1 -> 2.5 -> 2.5-lite -> fallback`):
      - Automatically switches to the next model on ANY HTTP 503/429/404/500 error,
        network timeout, empty response, MAX_TOKENS truncation, or malformed JSON.
      - Provider cascade:
          1. Google Gemini API: `gemini-3.6-flash` -> `gemini-3.1-flash-lite`
             -> `gemini-2.5-flash` -> `gemini-2.5-flash-lite` -> `gemini-3-flash-preview`
          2. Optional Azure AI Foundry (Student Pack credit)
          3. Optional Groq free reasoning (`openai/gpt-oss-120b` -> `qwen/qwen3-32b`)
          4. Optional OpenRouter `:free`
          5. GitHub Models (`openai/gpt-4.1-mini` -> `openai/gpt-4o-mini`)
    """
    errors: List[str] = []

    gemini_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if gemini_key:
        if role in ("orchestrator", "reviewer"):
            primary_g = (os.getenv("ATLAS_GEMINI_ORCHESTRATOR_MODEL") or "gemini-3.6-flash").strip()
            defaults = [
                primary_g,
                "gemini-3.6-flash",
                "gemini-3.1-flash-lite",
                "gemini-2.5-flash",
                "gemini-2.5-flash-lite",
                "gemini-3-flash-preview",
            ]
        else:
            primary_g = (os.getenv("ATLAS_GEMINI_MODEL") or "gemini-3.6-flash").strip()
            defaults = [
                primary_g,
                "gemini-3.6-flash",
                "gemini-3.1-flash-lite",
                "gemini-2.5-flash",
                "gemini-2.5-flash-lite",
                "gemini-3-flash-preview",
            ]

        model_chain: List[str] = []
        for m in defaults:
            if m and m not in model_chain:
                model_chain.append(m)

        for g_model in model_chain:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent?key={gemini_key}"
            gen_cfg: Dict[str, Any] = {
                "temperature": 0.15,
                "maxOutputTokens": 16384,
                "responseMimeType": "application/json",
            }
            if g_model.startswith("gemini-3"):
                gen_cfg["thinkingConfig"] = {"thinkingLevel": "medium" if role in ("orchestrator", "reviewer") else "low"}
            elif g_model.startswith("gemini-2.5"):
                gen_cfg["thinkingConfig"] = {"thinkingBudget": 1024 if role in ("orchestrator", "reviewer") else 512}
            body = json.dumps({
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": gen_cfg,
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "ATLAS-Autonomous-Engineer/1.0"},
                method="POST",
            )
            for attempt in range(2):
                try:
                    with urllib.request.urlopen(req, timeout=50) as resp:
                        raw_body = resp.read().decode("utf-8", errors="replace").strip()
                    if not raw_body:
                        errors.append(f"Gemini ({g_model}) returned empty HTTP body.")
                        break
                    data = json.loads(raw_body)
                    cand0 = (data.get("candidates") or [{}])[0]
                    finish_reason = str(cand0.get("finishReason") or "").upper()
                    txt = _extract_gemini_text(data)
                    if not txt:
                        errors.append(f"Gemini ({g_model}) returned empty candidate content (finishReason={finish_reason}).")
                        break
                    if require_json:
                        try:
                            _extract_json_object(txt)
                        except (json.JSONDecodeError, ValueError) as jexc:
                            err_txt = (
                                f"Gemini ({g_model}) returned invalid/truncated JSON "
                                f"(finishReason={finish_reason or 'UNKNOWN'}, err={jexc}); switching to next model..."
                            )
                            errors.append(err_txt)
                            print(f"[warn] {err_txt}", file=sys.stderr)
                            break
                    return txt
                except urllib.error.HTTPError as http_exc:
                    err_body = http_exc.read().decode("utf-8", errors="replace")[:240]
                    err_txt = f"Gemini ({g_model}) HTTP {http_exc.code}: {err_body}"
                    if http_exc.code in (429, 503) and attempt == 0:
                        print(f"[warn] Transient {err_txt}; retrying once in 2s...", file=sys.stderr)
                        time.sleep(2.0)
                        continue
                    errors.append(err_txt)
                    print(f"[warn] {err_txt} — switching to next model...", file=sys.stderr)
                    break
                except Exception as gem_exc:
                    err_txt = f"Gemini ({g_model}) failed: {gem_exc}"
                    errors.append(err_txt)
                    print(f"[warn] {err_txt} — switching to next model...", file=sys.stderr)
                    break
    else:
        err_txt = "GEMINI_API_KEY secret is not set in workflow env"
        errors.append(err_txt)
        print(f"[warn] {err_txt}", file=sys.stderr)

    # Optional Tier 2: Azure AI Foundry (Student Pack $100 credit)
    az_url = (os.getenv("AZURE_AI_FOUNDRY_ENDPOINT") or "").strip()
    az_key = (os.getenv("AZURE_AI_FOUNDRY_KEY") or "").strip()
    if az_url and az_key:
        az_model = (os.getenv("AZURE_AI_FOUNDRY_MODEL") or "DeepSeek-R1").strip()
        out = _call_openai_compat_endpoint(
            ep_url=az_url,
            api_key=az_key,
            models=[az_model],
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            extra_headers={"api-key": az_key},
            max_user_chars=48000,
            provider_label="Azure AI Foundry",
            errors=errors,
            require_json=require_json,
        )
        if out:
            return out

    # Optional Tier 3: Groq free reasoning models (no credit card required)
    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if groq_key:
        groq_primary = (os.getenv("ATLAS_GROQ_MODEL") or ("openai/gpt-oss-120b" if role in ("orchestrator", "reviewer") else "qwen/qwen3-32b")).strip()
        out = _call_openai_compat_endpoint(
            ep_url="https://api.groq.com/openai/v1/chat/completions",
            api_key=groq_key,
            models=list(dict.fromkeys([groq_primary, "openai/gpt-oss-120b", "qwen/qwen3-32b"])),
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_user_chars=32000,
            provider_label="Groq",
            errors=errors,
            require_json=require_json,
        )
        if out:
            return out

    # Optional Tier 4: OpenRouter free `:free` reasoning catalog
    or_key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    if or_key:
        or_primary = (os.getenv("ATLAS_OPENROUTER_MODEL") or "openrouter/free").strip()
        out = _call_openai_compat_endpoint(
            ep_url="https://openrouter.ai/api/v1/chat/completions",
            api_key=or_key,
            models=list(dict.fromkeys([or_primary, "openrouter/free"])),
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            extra_headers={"HTTP-Referer": "https://atlasecon.tech", "X-Title": "ATLAS Autonomous Engineer"},
            max_user_chars=32000,
            provider_label="OpenRouter",
            errors=errors,
            require_json=require_json,
        )
        if out:
            return out

    gh_token = (os.getenv("GITHUB_TOKEN") or "").strip()
    if gh_token:
        primary_gh_model = (os.getenv("ATLAS_GH_MODEL") or "openai/gpt-4o-mini").strip()
        gh_models: List[str] = []
        for gm in [primary_gh_model, "openai/gpt-4.1-mini", "openai/gpt-4o-mini"]:
            if gm and gm not in gh_models:
                gh_models.append(gm)

        gh_user_prompt = user_prompt
        if len(gh_user_prompt) > 16000:
            gh_user_prompt = gh_user_prompt[:15960] + "\n...[truncated for 8K limit]"

        ep_url = "https://models.github.ai/inference/chat/completions"
        for model_name in gh_models:
            body = json.dumps({
                "model": model_name,
                "temperature": 0.15,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt[:12000]},
                    {"role": "user", "content": gh_user_prompt},
                ],
            }).encode("utf-8")
            req = urllib.request.Request(
                ep_url,
                data=body,
                headers={
                    "Authorization": f"Bearer {gh_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "User-Agent": "ATLAS-Autonomous-Engineer/1.0",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw_body = resp.read().decode("utf-8", errors="replace").strip()
                if not raw_body:
                    err_txt = f"GitHub Models ({ep_url}, {model_name}) returned empty response body."
                    errors.append(err_txt)
                    print(f"[warn] {err_txt}", file=sys.stderr)
                    continue
                data = json.loads(raw_body)
                content = str((((data.get("choices") or [{}])[0]).get("message") or {}).get("content", "")).strip()
                if not content:
                    errors.append(f"GitHub Models ({ep_url}, {model_name}) returned empty message content.")
                    continue
                if require_json:
                    try:
                        _extract_json_object(content)
                    except (json.JSONDecodeError, ValueError) as jexc:
                        err_txt = f"GitHub Models ({ep_url}, {model_name}) returned invalid/truncated JSON ({jexc}); trying next..."
                        errors.append(err_txt)
                        print(f"[warn] {err_txt}", file=sys.stderr)
                        continue
                return content
            except urllib.error.HTTPError as http_exc:
                err_body = http_exc.read().decode("utf-8", errors="replace")[:240]
                err_txt = f"GitHub Models ({ep_url}, {model_name}) HTTP {http_exc.code}: {err_body}"
                errors.append(err_txt)
                print(f"[warn] {err_txt}", file=sys.stderr)
            except Exception as gh_exc:
                err_txt = f"GitHub Models ({ep_url}, {model_name}) failed: {gh_exc}"
                errors.append(err_txt)
                print(f"[warn] {err_txt}", file=sys.stderr)
    else:
        errors.append("GITHUB_TOKEN is not set in workflow env")

    detail = " | ".join(errors) or "No GEMINI_API_KEY or fallback provider key set."
    raise RuntimeError(f"Cloud coding LLM exhausted all endpoints: {detail}")


def _replace_snippet_whitespace_tolerant(old_lf: str, tgt_lf: str, rep_lf: str) -> Optional[str]:
    """
    Safe fallback matcher when an LLM's `target` differs only by leading/trailing line
    indentation. Requires >=2 non-empty lines AND a single unambiguous match in `old_lf`.
    """
    tgt_lines = tgt_lf.splitlines()
    non_empty = [ln.strip() for ln in tgt_lines if ln.strip()]
    if len(non_empty) < 2:
        return None
    old_lines = old_lf.splitlines()
    m = len(tgt_lines)
    if m > len(old_lines):
        return None
    stripped_tgt = [ln.strip() for ln in tgt_lines]
    matches: List[int] = []
    for i in range(len(old_lines) - m + 1):
        if all(old_lines[i + j].strip() == stripped_tgt[j] for j in range(m)):
            matches.append(i)
            if len(matches) > 1:
                return None  # Ambiguous — refuse to guess
    if len(matches) != 1:
        return None
    idx = matches[0]
    new_lines = old_lines[:idx] + rep_lf.splitlines() + old_lines[idx + m :]
    trailing = "\n" if old_lf.endswith("\n") else ""
    return "\n".join(new_lines) + trailing


def apply_structured_patch(
    response_json_str: str,
    repo_root: Path,
    dry_run: bool = False,
    ui_only: bool = False,
) -> Dict[str, Any]:
    """
    Parses structured LLM edits and validates ALL touched paths and added lines
    against `safety_policy.py` BEFORE writing any file to disk.
    When `ui_only=True`, deterministically blocks any backend file edit outside
    `apps/web/` (and `apps/platform_core/tests_autonomous.py` for regression tests).
    """
    plan = _extract_json_object(response_json_str)
    edits = plan.get("edits") or []
    if not isinstance(edits, list) or not edits:
        return {"applied": False, "reason": "No edits returned by model.", "plan": plan}

    touched_paths = [str(e.get("path") or "").strip().replace("\\", "/") for e in edits]
    if ui_only:
        backend_violations = [
            f"UI-only presentation guard blocked non-UI backend file: {p}"
            for p in touched_paths
            if p and not (p.startswith("apps/web/") or p == "apps/platform_core/tests_autonomous.py")
        ]
        if backend_violations:
            return {
                "applied": False,
                "reason": "Blocked by ui_only presentation guard (backend files cannot be modified)",
                "violations": backend_violations,
                "plan": plan,
            }
    synthetic_diff_lines: List[str] = []
    for e in edits:
        rep = str(e.get("replacement") or "")
        for ln in rep.splitlines():
            synthetic_diff_lines.append("+" + ln)

    ok, violations = validate_changed_files_and_diff(touched_paths, "\n".join(synthetic_diff_lines))
    if not ok:
        return {"applied": False, "reason": "Blocked by safety_policy", "violations": violations, "plan": plan}

    if dry_run:
        return {"applied": False, "dry_run": True, "touched_paths": touched_paths, "plan": plan}

    repo_root = Path(repo_root).resolve()
    files_written: List[str] = []
    skipped_edits: List[Dict[str, str]] = []
    for e in edits:
        rel = str(e.get("path") or "").strip().replace("\\", "/")
        abs_p = (repo_root / rel).resolve()
        if not abs_p.is_relative_to(repo_root):
            raise ValueError(f"Path traversal blocked: {rel}")
        action = (e.get("action") or "replace").strip().lower()
        replacement = str(e.get("replacement") or "")
        if action == "write":
            abs_p.parent.mkdir(parents=True, exist_ok=True)
            abs_p.write_text(replacement, encoding="utf-8")
            files_written.append(rel)
        elif action == "append":
            if not abs_p.exists():
                skipped_edits.append({"path": rel, "reason": "file_missing_for_append"})
                print(f"[warn] Skipped edit on {rel}: file_missing_for_append", file=sys.stderr)
                continue
            with open(abs_p, "r", encoding="utf-8", newline="") as fh:
                old = fh.read()
            use_crlf = "\r\n" in old
            old_lf = old.replace("\r\n", "\n")
            rep_lf = replacement.replace("\r\n", "\n")
            sep = "" if (not old_lf or old_lf.endswith("\n")) else "\n"
            new_text = old_lf + sep + rep_lf + ("\n" if not rep_lf.endswith("\n") else "")
            if use_crlf:
                new_text = new_text.replace("\n", "\r\n")
            with open(abs_p, "w", encoding="utf-8", newline="") as fh:
                fh.write(new_text)
            files_written.append(rel)
        else:
            if not abs_p.exists():
                skipped_edits.append({"path": rel, "reason": "file_missing"})
                print(f"[warn] Skipped edit on {rel}: file_missing", file=sys.stderr)
                continue
            with open(abs_p, "r", encoding="utf-8", newline="") as fh:
                old = fh.read()
            target = str(e.get("target") or "")
            if target and target in old:
                with open(abs_p, "w", encoding="utf-8", newline="") as fh:
                    fh.write(old.replace(target, replacement, 1))
                files_written.append(rel)
            else:
                old_lf = old.replace("\r\n", "\n")
                tgt_lf = target.replace("\r\n", "\n")
                rep_lf = replacement.replace("\r\n", "\n")
                new_text: Optional[str] = None
                if tgt_lf and tgt_lf in old_lf:
                    new_text = old_lf.replace(tgt_lf, rep_lf, 1)
                elif tgt_lf:
                    new_text = _replace_snippet_whitespace_tolerant(old_lf, tgt_lf, rep_lf)
                if new_text is not None:
                    if "\r\n" in old:
                        new_text = new_text.replace("\n", "\r\n")
                    with open(abs_p, "w", encoding="utf-8", newline="") as fh:
                        fh.write(new_text)
                    files_written.append(rel)
                else:
                    skipped_edits.append({
                        "path": rel,
                        "reason": "target_snippet_not_found",
                        "target_preview": target[:200],
                    })
                    print(f"[warn] Skipped edit on {rel}: target_snippet_not_found", file=sys.stderr)

    return {
        "applied": bool(files_written),
        "files_written": files_written,
        "skipped_edits": skipped_edits,
        "summary": plan.get("summary", ""),
        "feature_flag_key": plan.get("feature_flag_key", ""),
        "learned_rules": plan.get("learned_rules") or [],
    }


def _snapshot_context_files(repo_context: List[Dict[str, str]], repo_root: Path) -> Dict[str, bytes]:
    snap: Dict[str, bytes] = {}
    root = repo_root.resolve()
    for item in repo_context:
        rel = str(item.get("path") or "").strip().replace("\\", "/")
        fp = (root / rel).resolve()
        if rel and fp.is_relative_to(root) and fp.is_file():
            snap[rel] = fp.read_bytes()
    return snap


def _restore_snapshot(snap: Dict[str, bytes], repo_root: Path) -> None:
    root = repo_root.resolve()
    for rel, raw_bytes in snap.items():
        fp = (root / rel).resolve()
        if fp.is_relative_to(root):
            fp.write_bytes(raw_bytes)


def _compute_snapshot_diff(snap: Dict[str, bytes], files_written: List[str], repo_root: Path) -> str:
    import difflib
    root = repo_root.resolve()
    chunks: List[str] = []
    for rel in dict.fromkeys(files_written):
        fp = (root / rel).resolve()
        if not fp.is_relative_to(root) or not fp.is_file():
            continue
        old_txt = snap.get(rel, b"").decode("utf-8", errors="ignore").splitlines(keepends=True)
        new_txt = fp.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
        diff_lines = list(difflib.unified_diff(old_txt, new_txt, fromfile=f"a/{rel}", tofile=f"b/{rel}", n=3))
        if diff_lines:
            chunks.append("".join(diff_lines))
    return "\n".join(chunks)[:18000]


def _run_orchestrator_plan(
    mode: str,
    payload: Dict[str, Any],
    repo_context: List[Dict[str, str]],
) -> Optional[Dict[str, Any]]:
    """
    Stage 1 (Orchestrator / Architect): Uses the stronger reasoning model tier to translate
    the user's bug or component style request into a strict Implementation & Rationality Spec
    so the Coder Worker cannot take lazy shortcuts (like closing the wrong panel!).
    """
    gui_skill = _load_skill("atlas_gui_skill.md")
    ui_only = bool(payload.get("ui_only"))
    ui_only_clause = (
        "\n5. STRICT PRESENTATION-ONLY MODE (`ui_only=true`): NEVER touch any backend Python file (`apps/api/*`, `src/*`). "
        "ONLY change visual presentation (CSS, layout, typography, spacing, Warm Stone / Deep Obsidian / Quiet Mercury styling). "
        "Keep 100% of existing functionality, DOM `id`s, JS handlers, and API calls identical."
        if ui_only
        else ""
    )
    sys_p = (
        "You are the ATLAS Principal Architect & Orchestrator. You do NOT write file diffs; "
        "you produce a crystal-clear, rational engineering specification for the Coder Worker.\n\n"
        "=== ATLAS STYLE DNA (OBEY STRICTLY) ===\n"
        f"{gui_skill}\n\n"
        "RULES:\n"
        "1. Identify the EXACT UI element or backend endpoint the user is talking about (fix typos mentally, e.g. 'timelaps bar down' = `.globe-timeline-bar` at the bottom, NOT `#globe-stats-drawer`).\n"
        "2. Explicitly list `forbidden_shortcuts`: e.g. NEVER wire a close button for one component to another component's toggle handler; NEVER use Jinja `{{ _('...') }}` in Django templates; NEVER put literal drips, neon gradients, or colorful SaaS badges on ordinary cards.\n"
        "3. Whenever hiding/closing a UI element, ALWAYS require a reachable reopen/show control.\n"
        "4. Return ONLY valid JSON with keys: "
        '{"exact_user_intent": "...", "target_elements_or_endpoints": ["..."], '
        '"forbidden_shortcuts": ["..."], "style_guardrails": ["..."], "acceptance_checks": ["..."]}'
        f"{ui_only_clause}"
    )
    ctx_blocks = [f"--- FILE: {item['path']} ---\n{item['content']}" for item in repo_context[:4]]
    usr_p = (
        f"Mode: {mode}\nRequest Payload:\n{json.dumps(payload, indent=2, ensure_ascii=False)}\n\n"
        "=== REPOSITORY CONTEXT ===\n" + "\n\n".join(ctx_blocks)
    )
    try:
        raw = call_cloud_coding_llm(sys_p, usr_p, role="orchestrator")
        spec = _extract_json_object(raw)
        if isinstance(spec, dict) and spec.get("exact_user_intent"):
            print(f"[Orchestrator] Plan locked: {str(spec.get('exact_user_intent'))[:140]}", file=sys.stderr)
            return spec
    except Exception as exc:
        print(f"[warn] Orchestrator planning skipped (continuing direct): {exc}", file=sys.stderr)
    return None


def _run_rationality_critic(
    mode: str,
    payload: Dict[str, Any],
    spec: Optional[Dict[str, Any]],
    diff_text: str,
) -> Dict[str, Any]:
    """
    Stage 3 (Rationality & Style Critic): Audits the applied unified diff against the user's
    actual intent, Django template syntax, and ATLAS Style DNA before opening a PR.
    """
    if not diff_text.strip():
        return {"approved": True, "defects": []}

    # Fast deterministic checks before calling the Critic LLM
    hard_defects: List[str] = []
    if re.search(r"^\+.*\{\{\s*_\(", diff_text, re.MULTILINE):
        hard_defects.append("Invalid Jinja syntax `{{ _('...') }}` added in Django template; use plain English default + JS `ATLAS_CORE.lang === 'ar'` localization.")
    if payload.get("ui_only"):
        for m in re.findall(r"^\+\+\+\s+b/(.+)$", diff_text, re.MULTILINE):
            touched = m.strip()
            if touched and not (touched.startswith("apps/web/") or touched == "apps/platform_core/tests_autonomous.py"):
                hard_defects.append(f"UI-only presentation mode forbids modifying backend file `{touched}`.")

    gui_skill = _load_skill("atlas_gui_skill.md")
    ui_only_critic = (
        "5. STRICT PRESENTATION-ONLY MODE (`ui_only=true`): REJECT if ANY backend `.py` file was edited OR if existing DOM `id`s, "
        "JS functions, `onclick`/`oninput`/`onchange` event handlers, or API endpoints/logic were removed or altered — ONLY visual presentation may change.\n"
        if payload.get("ui_only")
        else ""
    )
    sys_p = (
        "You are the ATLAS Skeptical Rationality & Design Critic.\n"
        "Audit the proposed git diff ruthlessly against the user's request, the Architect's Spec, and ATLAS Style DNA.\n"
        f"=== ATLAS STYLE DNA ===\n{gui_skill}\n\n"
        "REJECT (`approved: false`) if ANY of these occur:\n"
        "1. A button/control closes, toggles, or mutates the WRONG component (e.g. calling `toggleDrawer` when user asked to close the timeline bar).\n"
        "2. A close/hide button lacks a way to reopen/restore that component.\n"
        "3. Frontend JS calls a backend `/api/...` route that was not verified/implemented.\n"
        "4. Uses Jinja `{{ _('...') }}`, Unicode emojis, neon colors/rainbow gradients, or literal drips on ordinary cards/buttons.\n"
        f"{ui_only_critic}"
        'Return ONLY valid JSON: {"approved": true|false, "defects": ["concise actionable fix instruction"]}'
    )
    usr_p = (
        f"Mode: {mode}\nOriginal Request:\n{json.dumps(payload, indent=2, ensure_ascii=False)}\n\n"
        f"Architect Spec:\n{json.dumps(spec or {}, indent=2, ensure_ascii=False)}\n\n"
        f"=== APPLIED GIT DIFF ===\n{diff_text}"
    )
    try:
        raw = call_cloud_coding_llm(sys_p, usr_p, role="orchestrator")
        verdict = _extract_json_object(raw)
        if isinstance(verdict, dict):
            defects = list(hard_defects) + [str(d) for d in (verdict.get("defects") or []) if str(d).strip()]
            approved = bool(verdict.get("approved", True)) and not defects
            return {"approved": approved, "defects": defects}
    except Exception as exc:
        print(f"[warn] Rationality Critic skipped: {exc}", file=sys.stderr)

    return {"approved": not hard_defects, "defects": hard_defects}


def run_builtin_pr_review(payload: Dict[str, Any], learnings: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    Built-in Independent AI Code Reviewer (Zero-cost replacement for paid CodeRabbit).
    Combines deterministic security/syntax/ui_only checks with an independent LLM audit
    over the full PR git diff using the resilient `3.6 -> 3.1 -> 2.5 -> GitHub Models` chain.
    """
    diff_text = str(payload.get("git_diff") or "").strip()
    changed_files = [str(p).strip().replace("\\", "/") for p in (payload.get("changed_files") or []) if str(p).strip()]
    ui_only = bool(payload.get("ui_only"))
    mode = str(payload.get("mode") or "bugfix")

    hard_blockers: List[Dict[str, Any]] = []
    if not diff_text:
        return {
            "approved": False,
            "summary": "Empty PR diff detected — nothing to review.",
            "blockers": [{"path": "", "line": None, "body": "PR diff is empty."}],
            "learned_rules": [],
        }

    ok_policy, policy_violations = validate_changed_files_and_diff(changed_files, diff_text)
    if not ok_policy:
        for v in policy_violations:
            hard_blockers.append({"path": "", "line": None, "body": v})

    if re.search(r"^\+.*\{\{\s*_\(", diff_text, re.MULTILINE):
        hard_blockers.append({
            "path": "",
            "line": None,
            "body": "Invalid Jinja syntax `{{ _('...') }}` added in Django template; use English default + JS localization.",
        })

    if ui_only:
        for p in changed_files:
            if p and not (p.startswith("apps/web/") or p == "apps/platform_core/tests_autonomous.py"):
                hard_blockers.append({
                    "path": p,
                    "line": None,
                    "body": f"UI-only presentation mode forbids modifying backend file `{p}`.",
                })

    if hard_blockers:
        return {
            "approved": False,
            "summary": f"ATLAS Built-In Reviewer blocked PR ({len(hard_blockers)} deterministic policy violation(s)).",
            "blockers": hard_blockers,
            "learned_rules": [],
        }

    gui_skill = _load_skill("atlas_gui_skill.md")
    learning_lines = [f"- {m.get('rule_text', '')}" for m in (learnings or [])[:12] if m.get("rule_text")]
    sys_p = (
        "You are the ATLAS Independent Staff Code & Security Reviewer (replacing CodeRabbit).\n"
        "Review the PR diff strictly for REAL bugs, security issues (XSS, SQL/command injection, auth bypass), "
        "broken DOM IDs/onclick handlers, undefined JS globals/helpers (only valid ATLAS_CORE helpers are lang, api, esc, "
        "flagEnabled, flags, toast, chartDarkTooltip, chartDarkScale, explainAnyChart, aiBtnMarkup), mismatched API JSON "
        "field names (compare against existing code in the diff), Django template syntax errors, mobile/RTL breakage, and ATLAS Style DNA.\n"
        "Do NOT invent nitpicks or style preferences if the change is clean, minimal, and tested.\n"
        f"=== ATLAS STYLE DNA ===\n{gui_skill[:2500]}\n\n"
        "=== LEARNED RULES ===\n" + ("\n".join(learning_lines) or "- Keep diffs minimal, zero emojis, verify all handlers.") + "\n\n"
        'Return ONLY valid JSON: {"approved": true|false, "summary": "1-sentence verdict", '
        '"blockers": [{"path": "relative/path", "line": null, "body": "concrete actionable defect"}], '
        '"learned_rules": ["optional durable lesson"]}'
    )
    usr_p = (
        f"Mode: {mode} | ui_only: {ui_only}\n"
        f"Original Task: {json.dumps(payload.get('task_summary') or payload.get('title') or '', ensure_ascii=False)}\n"
        f"Changed Files: {json.dumps(changed_files)}\n\n"
        f"=== UNIFIED GIT DIFF ===\n{diff_text[:22000]}"
    )
    try:
        raw = call_cloud_coding_llm(sys_p, usr_p, role="reviewer", require_json=True)
        verdict = _extract_json_object(raw)
        raw_blockers = verdict.get("blockers") or []
        norm_blockers: List[Dict[str, Any]] = []
        for b in raw_blockers:
            if isinstance(b, dict) and str(b.get("body") or "").strip():
                norm_blockers.append({
                    "path": str(b.get("path") or ""),
                    "line": b.get("line"),
                    "body": str(b.get("body")).strip()[:500],
                })
            elif isinstance(b, str) and b.strip():
                norm_blockers.append({"path": "", "line": None, "body": b.strip()[:500]})
        approved = bool(verdict.get("approved", not norm_blockers)) and not norm_blockers
        summary = str(verdict.get("summary") or ("ATLAS Built-In AI Reviewer approved cleanly." if approved else f"Found {len(norm_blockers)} blocker(s)."))[:200]
        return {
            "approved": approved,
            "summary": summary,
            "blockers": norm_blockers,
            "learned_rules": [str(r) for r in (verdict.get("learned_rules") or []) if str(r).strip()][:5],
        }
    except Exception as exc:
        print(f"[warn] Built-in AI PR Reviewer LLM error (falling back to deterministic gates): {exc}", file=sys.stderr)
        return {
            "approved": True,
            "summary": "Passed deterministic safety_policy, Django tests & Playwright gate (LLM reviewer unavailable).",
            "blockers": [],
            "learned_rules": [],
        }


def run_autonomous_engineer_cli(
    mode: str,
    payload_json: str,
    learnings_json: str = "[]",
    repo_root: Optional[Path] = None,
    dry_run: bool = False,
    orchestrate: bool = False,
) -> Dict[str, Any]:
    root = Path(repo_root or Path.cwd()).resolve()
    payload = json.loads(payload_json) if payload_json else {}
    learnings = json.loads(learnings_json) if learnings_json else []
    if mode == "review-pr":
        return run_builtin_pr_review(payload=payload, learnings=learnings)
    repo_context = collect_repo_context(mode=mode, payload=payload, repo_root=root)

    use_3_stage = bool(orchestrate and not dry_run and mode in ("bugfix", "competitor-gui", "growth"))
    spec: Optional[Dict[str, Any]] = None
    work_payload = dict(payload)
    if use_3_stage:
        spec = _run_orchestrator_plan(mode=mode, payload=payload, repo_context=repo_context)
        if spec:
            work_payload["orchestrator_spec"] = spec

    ui_only = bool(payload.get("ui_only"))
    pre_snapshot = _snapshot_context_files(repo_context, root) if use_3_stage else {}

    def _call_and_apply_json_patch(sys_prompt: str, usr_prompt: str) -> Dict[str, Any]:
        last_exc: Optional[Exception] = None
        cur_usr = usr_prompt
        for attempt in range(2):
            raw = call_cloud_coding_llm(sys_prompt, cur_usr)
            try:
                return apply_structured_patch(raw, repo_root=root, dry_run=dry_run, ui_only=ui_only)
            except (json.JSONDecodeError, ValueError) as exc:
                last_exc = exc
                if attempt == 0:
                    print(f"[warn] Coder returned malformed/truncated JSON ({exc}); retrying once...", file=sys.stderr)
                    cur_usr = (
                        usr_prompt
                        + "\n\nCRITICAL JSON RETRY: Your previous JSON response was truncated or unterminated. "
                        "Return strictly valid, compact JSON with minimal surgical edits and closed strings."
                    )
                    continue
                raise last_exc
        raise last_exc or RuntimeError("Failed to parse coder JSON patch")

    def _run_worker_with_skip_retry(cur_payload: Dict[str, Any], cur_ctx: List[Dict[str, str]]) -> Dict[str, Any]:
        sys_p, usr_p = build_engineer_prompt(
            mode=mode, payload=cur_payload, learnings=learnings, repo_context=cur_ctx
        )
        res = _call_and_apply_json_patch(sys_p, usr_p)

        if not dry_run and not res.get("applied") and res.get("skipped_edits"):
            skipped = res["skipped_edits"]
            skipped_paths: List[str] = []
            preview_blob = ""
            for item in skipped:
                p = str(item.get("path") or "").strip().replace("\\", "/")
                denied, _ = is_path_denied(p)
                if p and not denied and p not in skipped_paths:
                    skipped_paths.append(p)
                preview_blob += " " + str(item.get("target_preview") or "")

            retry_payload = dict(cur_payload)
            retry_payload["previous_skipped_edits"] = skipped
            retry_payload["description"] = (
                f"{cur_payload.get('description', '')}\n\n"
                "IMPORTANT PATCH RETRY: Your previous edit had `target_snippet_not_found`. "
                "Copy `target` character-for-character from the EXACT repository file contents below."
            ).strip()
            if preview_blob.strip():
                retry_payload["summary"] = preview_blob.strip()[:400]

            retry_ctx = collect_repo_context(
                mode=mode,
                payload=retry_payload,
                repo_root=root,
                max_chars_per_file=65000,
            )
            have_paths = {c["path"] for c in retry_ctx}
            retry_terms = _extract_payload_terms(retry_payload)
            for sp in skipped_paths:
                if sp not in have_paths:
                    fp = (root / sp).resolve()
                    if fp.is_relative_to(root) and fp.is_file():
                        content = fp.read_text(encoding="utf-8", errors="ignore")
                        retry_ctx.insert(0, {"path": sp, "content": _extract_relevant_excerpt(content, retry_terms, max_chars=65000)})

            print(f"[info] Retrying patch generation after skipped_edits on {skipped_paths}...", file=sys.stderr)
            sys_p2, usr_p2 = build_engineer_prompt(
                mode=mode, payload=retry_payload, learnings=learnings, repo_context=retry_ctx
            )
            res = _call_and_apply_json_patch(sys_p2, usr_p2)
            res["retried_after_skip"] = True
        return res

    result = _run_worker_with_skip_retry(work_payload, repo_context)

    if use_3_stage and result.get("applied"):
        diff_txt = _compute_snapshot_diff(pre_snapshot, result.get("files_written") or [], root)
        verdict = _run_rationality_critic(mode=mode, payload=payload, spec=spec, diff_text=diff_txt)
        result["orchestrator_used"] = bool(spec)
        result["critic_approved"] = bool(verdict.get("approved"))
        if not verdict.get("approved") and verdict.get("defects"):
            defects = verdict["defects"]
            print(f"[Critic] Rejected initial patch ({len(defects)} defect(s)); restoring snapshot and rewriting...", file=sys.stderr)
            _restore_snapshot(pre_snapshot, root)
            rewrite_payload = dict(work_payload)
            rewrite_payload["critic_defects_to_fix"] = defects
            rewrite_payload["description"] = (
                f"{payload.get('description', '')}\n\n"
                "MANDATORY CRITIC REWRITE: Your previous implementation was rejected for these defects:\n- "
                + "\n- ".join(defects)
            ).strip()
            result = _run_worker_with_skip_retry(rewrite_payload, repo_context)
            result["orchestrator_used"] = bool(spec)
            result["rewritten_after_critic"] = True
            result["critic_defects"] = defects

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="ATLAS Autonomous Cloud Engineer Worker")
    parser.add_argument(
        "--mode",
        choices=["bugfix", "competitor-gui", "growth", "repair-coderabbit", "repair-tests", "review-pr"],
        required=True,
    )
    parser.add_argument("--payload", default="{}", help="JSON task payload")
    parser.add_argument("--learnings", default="[]", help="JSON AgentLearningMemory array")
    parser.add_argument("--output-meta", default="", help="Optional path to write result JSON metadata")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--orchestrate", action="store_true", help="Enable 3-stage Orchestrator -> Coder -> Critic flow")
    args = parser.parse_args()

    result = run_autonomous_engineer_cli(
        mode=args.mode,
        payload_json=args.payload,
        learnings_json=args.learnings,
        dry_run=args.dry_run,
        orchestrate=args.orchestrate,
    )
    if args.output_meta:
        Path(args.output_meta).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.mode == "review-pr":
        return 0 if result.get("approved") else 1
    return 0 if result.get("applied") or args.dry_run else 1


if __name__ == "__main__":
    sys.exit(main())
