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
    "/globe/": ["apps/web/templates/web/globe.html", "apps/api/routers_macro.py"],
    "/news/": ["apps/web/templates/web/news.html", "apps/api/routers_household.py", "src/llm/atlas_rag.py"],
    "/indexes/": ["apps/web/templates/web/indexes.html", "apps/api/routers_household.py", "apps/api/services/v2_engines.py"],
    "/analytics/": ["apps/web/templates/web/analytics.html", "apps/api/routers_macro.py", "src/forecasting/multi_horizon.py"],
    "/trust/": ["apps/web/templates/web/trust.html", "apps/api/routers_admin_lab.py", "src/forecasting/truth_auditor.py"],
    "/pricing/": ["apps/web/templates/web/pricing.html", "apps/web/templates/web/landing.html"],
    "/market/": ["apps/web/templates/web/market.html", "apps/api/routers_household.py"],
    "/wallet/": ["apps/web/templates/web/wallet_inflation.html", "apps/api/routers_household.py"],
    "/wallet/inflation/": ["apps/web/templates/web/wallet_inflation.html", "apps/api/routers_household.py"],
    "/wallet/telegram/": ["apps/web/templates/web/wallet_telegram.html", "apps/api/routers_household.py"],
    "/wallet/seasonal/": ["apps/web/templates/web/wallet_seasonal.html", "apps/api/routers_household.py"],
    "/lab/": ["apps/web/templates/web/lab.html", "apps/api/routers_admin_lab.py"],
    "/org/": ["apps/web/templates/web/org_portal.html", "apps/api/routers_admin_lab.py"],
    "/admin-panel/": ["apps/web/templates/web/admin_panel.html", "apps/api/routers_admin_lab.py"],
    "/": ["apps/web/templates/web/landing.html", "apps/web/templates/web/base_app.html"],
    "/app/": ["apps/web/templates/web/overview.html", "apps/web/templates/web/base_app.html"],
}


def _load_skill(filename: str) -> str:
    p = SKILLS_DIR / filename
    return p.read_text(encoding="utf-8") if p.exists() else ""


_STOP_WORDS = {
    "that", "this", "with", "from", "like", "have", "what", "when", "where", "page",
    "button", "buuton", "list", "lists", "close", "open", "true", "false", "none",
    "file", "line", "error", "atlas", "panel", "control", "admin", "make", "add",
}


def _extract_payload_terms(payload: Dict[str, Any]) -> List[Tuple[str, float]]:
    """Builds weighted search phrases/tokens from a bug/upgrade/repair payload."""
    terms: List[Tuple[str, float]] = []
    seen = set()

    def _add(term: str, weight: float) -> None:
        t = " ".join((term or "").lower().split())
        if len(t) >= 4 and t not in seen:
            seen.add(t)
            terms.append((t, weight))

    primary_blob = " ".join(
        str(payload.get(k) or "") for k in ("title", "description", "summary")
    )
    for seg in re.split(r"[:,\n;|]+", primary_blob):
        clean_seg = " ".join(seg.strip().split())
        if len(clean_seg) >= 6:
            _add(clean_seg, 5.0)
        words = [w for w in re.findall(r"[A-Za-z0-9_-]{3,}", clean_seg)]
        for i in range(len(words) - 1):
            _add(f"{words[i]} {words[i + 1]}", 3.5)
        for w in words:
            wl = w.lower()
            if len(wl) >= 4 and wl not in _STOP_WORDS:
                _add(wl, 2.0)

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

    return terms[:35]


def _extract_relevant_excerpt(content: str, terms: List[Tuple[str, float]], max_chars: int = 28000) -> str:
    """
    Returns full content when <= max_chars; otherwise merges the file header with
    keyword-matched windows (+/-65 lines) and linked JS handler windows so large files
    like admin_panel.html expose the exact section to edit.
    """
    if len(content) <= max_chars:
        return content

    lines = content.splitlines()
    n = len(lines)
    if n == 0:
        return ""

    windows: List[Tuple[int, int]] = [(0, min(n, 55))]
    if n > 90:
        # Always include the closing block (e.g. closing JS object methods in large HTML templates)
        windows.append((max(55, n - 35), n))
    scored: List[Tuple[float, int]] = []
    for idx, ln in enumerate(lines):
        low = ln.lower()
        score = sum(w for term, w in terms if term in low)
        if score > 0:
            scored.append((score, idx))

    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen_anchors: List[int] = []
    for _, idx in scored:
        if all(abs(idx - a) >= 40 for a in chosen_anchors):
            chosen_anchors.append(idx)
            windows.append((max(0, idx - 65), min(n, idx + 66)))
        if len(chosen_anchors) >= 5:
            break

    # Follow HTML id="..." / onclick="..." handles into <script> blocks further down
    ref_tokens: List[str] = []
    for a in chosen_anchors[:3]:
        snippet = "\n".join(lines[max(0, a - 10) : min(n, a + 25)])
        for m in re.findall(r'(?:id|onclick)\s*=\s*["\']([A-Za-z0-9_.-]{4,})', snippet):
            base_tok = m.split("(")[0].split(".")[-1]
            if base_tok not in ref_tokens:
                ref_tokens.append(base_tok)

    js_windows = 0
    if ref_tokens:
        for idx in range(min(n, (chosen_anchors[0] + 30) if chosen_anchors else 55), n):
            ln = lines[idx]
            if any(tok in ln for tok in ref_tokens[:8]):
                windows.append((max(0, idx - 40), min(n, idx + 41)))
                js_windows += 1
                if js_windows >= 2:
                    break

    if len(windows) == 1 and n > 55:
        mid = n // 2
        windows.append((max(55, mid - 50), min(n, mid + 50)))

    windows.sort()
    merged: List[List[int]] = []
    for s, e in windows:
        if not merged or s > merged[-1][1] + 5:
            merged.append([s, e])
        else:
            merged[-1][1] = max(merged[-1][1], e)

    out_parts: List[str] = []
    total_len = 0
    prev_end = 0
    tail_window = merged[-1] if (len(merged) > 1 and merged[-1][1] == n) else None
    body_windows = merged[:-1] if tail_window else merged
    tail_chunk = ""
    if tail_window:
        tail_chunk = "\n".join(lines[tail_window[0] : tail_window[1]])
    body_budget = max(2000, max_chars - (len(tail_chunk) + 80 if tail_chunk else 0))

    for s, e in body_windows:
        if s > prev_end:
            marker = f"... [lines {prev_end + 1}-{s} omitted] ..."
            out_parts.append(marker)
            total_len += len(marker) + 1
        chunk_lines = [lines[ln_no - 1] for ln_no in range(s + 1, e + 1)]
        chunk = "\n".join(chunk_lines)
        if total_len + len(chunk) > body_budget:
            rem = max(400, body_budget - total_len)
            chunk = chunk[:rem] + "\n... [truncated]"
            out_parts.append(chunk)
            prev_end = e
            break
        out_parts.append(chunk)
        total_len += len(chunk) + 1
        prev_end = e

    if tail_window and tail_chunk:
        if tail_window[0] > prev_end:
            out_parts.append(f"... [lines {prev_end + 1}-{tail_window[0]} omitted] ...")
        out_parts.append(tail_chunk)

    return "\n".join(out_parts)


def collect_repo_context(
    mode: str,
    payload: Dict[str, Any],
    repo_root: Optional[Path] = None,
    max_files: int = 5,
    max_chars_per_file: int = 28000,
) -> List[Dict[str, str]]:
    """
    Collects editable repository file contents relevant to the current task using
    keyword-windowed excerpts on large files so the Cloud Engineer never patches blind.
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

    blob = f"{payload.get('title', '')} {payload.get('description', '')}".lower()
    if any(k in blob for k in ("rag", "ask", "gemini", "llm")):
        for rel in ("src/llm/atlas_rag.py", "src/llm/atlas_db_tools.py", "src/llm/real_llm_engine.py", "apps/web/templates/web/wallet_ask.html"):
            _queue(rel)
    if "globe" in blob:
        _queue("apps/web/templates/web/globe.html")
    if "index" in blob or "gold" in blob:
        _queue("apps/web/templates/web/indexes.html")

    if not candidates:
        for rel in ("apps/web/templates/web/base_app.html", "apps/web/templates/web/landing.html"):
            _queue(rel)

    terms = _extract_payload_terms(payload)
    ctx: List[Dict[str, str]] = []
    for rel in candidates[:max_files]:
        fp = (root / rel).resolve()
        if fp.is_relative_to(root) and fp.is_file():
            content = fp.read_text(encoding="utf-8", errors="ignore")
            excerpt = _extract_relevant_excerpt(content, terms, max_chars=max_chars_per_file)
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
            "MANDATORY REPRODUCE-FIRST TDD CONTRACT:\n"
            "1. Include a targeted regression test edit in `apps/platform_core/tests_autonomous.py` that reproduces the exact bug.\n"
            "2. Include the minimal surgical code/template fix resolving the root cause. Whenever you add an `onclick=\"OBJ.fn(...)\"` button in HTML, ALWAYS ensure `OBJ.fn` is defined in `<script>` in the same edit plan, and keep visible text bilingual EN/AR without redundant English-only `aria-label`.\n"
            "3. ATLAS test conventions: gated routes (`/admin-panel/`, `/wallet/*`, `/app/`) require `c.post('/api/auth/demo-login', data=json.dumps({'role': 'admin'}), content_type='application/json')` first; indent new methods inside `AutonomousPlatformCoreTests` with 4 spaces; zero Unicode emojis.\n"
            "4. Never touch auth, RBAC, billing, settings, migrations, or workflows."
        ),
        "repair-tests": (
            "FAILING TEST SELF-REPAIR CONTRACT (`repair-tests`):\n"
            "1. Inspect the exact Django `manage.py test` traceback (`error_output`), `skipped_edits`, and `git_diff` in the payload.\n"
            "2. Fix the root cause cleanly (either the missing/mismatched template/code edit OR the broken test assertion/auth setup) WITHOUT deleting the new regression test.\n"
            "3. ATLAS test conventions: gated routes (`/admin-panel/`, `/wallet/*`, `/app/`) require `c.post('/api/auth/demo-login', data=json.dumps({'role': 'admin'}), content_type='application/json')` before `c.get(...)`; indent test methods inside `AutonomousPlatformCoreTests` with 4 spaces; zero Unicode emojis."
        ),
        "competitor-gui": (
            "COMPETITOR-BENCHMARKED GUI UPGRADE CONTRACT:\n"
            "1. Follow `atlas_gui_skill.md` strictly (zero emojis, responsive 375px flex-wrap, bilingual EN/AR, RTL logical CSS).\n"
            "2. Bind strictly to existing verified ATLAS APIs; never invent fake placeholder metrics.\n"
            "3. Supply a unique snake_case `feature_flag_key` so Admin can toggle this UI improvement instantly."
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


def call_cloud_coding_llm(system_prompt: str, user_prompt: str) -> str:
    """
    Calls free Google AI Studio Gemini API (primary via GEMINI_API_KEY, 1M context window)
    or free GitHub Models API (fallback via GITHUB_TOKEN on models.github.ai).
    Zero paid server keys required.
    """
    errors: List[str] = []

    gemini_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if gemini_key:
        primary_g = (os.getenv("ATLAS_GEMINI_MODEL") or "gemini-3.1-flash-lite").strip()
        model_chain: List[str] = []
        for m in [primary_g, "gemini-3.1-flash-lite", "gemini-flash-latest", "gemini-3-flash-preview"]:
            if m and m not in model_chain:
                model_chain.append(m)

        for g_model in model_chain:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent?key={gemini_key}"
            body = json.dumps({
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": 0.15,
                    "maxOutputTokens": 4096,
                    "responseMimeType": "application/json",
                },
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "ATLAS-Autonomous-Engineer/1.0"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw_body = resp.read().decode("utf-8", errors="replace").strip()
                if not raw_body:
                    errors.append(f"Gemini ({g_model}) returned empty HTTP body.")
                    continue
                data = json.loads(raw_body)
                txt = _extract_gemini_text(data)
                if txt:
                    return txt
                errors.append(f"Gemini ({g_model}) returned empty candidate content.")
            except urllib.error.HTTPError as http_exc:
                err_body = http_exc.read().decode("utf-8", errors="replace")[:240]
                err_txt = f"Gemini ({g_model}) HTTP {http_exc.code}: {err_body}"
                errors.append(err_txt)
                print(f"[warn] {err_txt}", file=sys.stderr)
            except Exception as gem_exc:
                err_txt = f"Gemini ({g_model}) failed: {gem_exc}"
                errors.append(err_txt)
                print(f"[warn] {err_txt}", file=sys.stderr)
    else:
        err_txt = "GEMINI_API_KEY secret is not set in workflow env"
        errors.append(err_txt)
        print(f"[warn] {err_txt}", file=sys.stderr)

    gh_token = (os.getenv("GITHUB_TOKEN") or "").strip()
    if gh_token:
        primary_gh_model = (os.getenv("ATLAS_GH_MODEL") or "openai/gpt-4o-mini").strip()
        gh_models: List[str] = []
        for gm in [primary_gh_model, "openai/gpt-4.1-mini"]:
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
                content = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content", "")
                if str(content).strip():
                    return str(content)
                errors.append(f"GitHub Models ({ep_url}, {model_name}) returned empty message content.")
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

    detail = " | ".join(errors) or "No GEMINI_API_KEY or GITHUB_TOKEN set."
    raise RuntimeError(f"Cloud coding LLM exhausted all endpoints: {detail}")


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    txt = (raw_text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", txt, re.DOTALL)
    if m:
        txt = m.group(1)
    return json.loads(txt)


def apply_structured_patch(
    response_json_str: str,
    repo_root: Path,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Parses structured LLM edits and validates ALL touched paths and added lines
    against `safety_policy.py` BEFORE writing any file to disk.
    """
    plan = _extract_json_object(response_json_str)
    edits = plan.get("edits") or []
    if not isinstance(edits, list) or not edits:
        return {"applied": False, "reason": "No edits returned by model.", "plan": plan}

    touched_paths = [str(e.get("path") or "").strip() for e in edits]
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
                if tgt_lf and tgt_lf in old_lf:
                    new_text = old_lf.replace(tgt_lf, rep_lf, 1)
                    if "\r\n" in old:
                        new_text = new_text.replace("\n", "\r\n")
                    with open(abs_p, "w", encoding="utf-8", newline="") as fh:
                        fh.write(new_text)
                    files_written.append(rel)
                else:
                    skipped_edits.append({"path": rel, "reason": "target_snippet_not_found"})
                    print(f"[warn] Skipped edit on {rel}: target_snippet_not_found", file=sys.stderr)

    return {
        "applied": bool(files_written),
        "files_written": files_written,
        "skipped_edits": skipped_edits,
        "summary": plan.get("summary", ""),
        "feature_flag_key": plan.get("feature_flag_key", ""),
        "learned_rules": plan.get("learned_rules") or [],
    }


def run_autonomous_engineer_cli(
    mode: str,
    payload_json: str,
    learnings_json: str = "[]",
    repo_root: Optional[Path] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    root = Path(repo_root or Path.cwd()).resolve()
    payload = json.loads(payload_json) if payload_json else {}
    learnings = json.loads(learnings_json) if learnings_json else []
    repo_context = collect_repo_context(mode=mode, payload=payload, repo_root=root)
    sys_p, usr_p = build_engineer_prompt(
        mode=mode, payload=payload, learnings=learnings, repo_context=repo_context
    )
    raw = call_cloud_coding_llm(sys_p, usr_p)
    return apply_structured_patch(raw, repo_root=root, dry_run=dry_run)


def main() -> int:
    parser = argparse.ArgumentParser(description="ATLAS Autonomous Cloud Engineer Worker")
    parser.add_argument(
        "--mode",
        choices=["bugfix", "competitor-gui", "growth", "repair-coderabbit", "repair-tests"],
        required=True,
    )
    parser.add_argument("--payload", default="{}", help="JSON task payload")
    parser.add_argument("--learnings", default="[]", help="JSON AgentLearningMemory array")
    parser.add_argument("--output-meta", default="", help="Optional path to write result JSON metadata")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    result = run_autonomous_engineer_cli(
        mode=args.mode,
        payload_json=args.payload,
        learnings_json=args.learnings,
        dry_run=args.dry_run,
    )
    if args.output_meta:
        Path(args.output_meta).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("applied") or args.dry_run else 1


if __name__ == "__main__":
    sys.exit(main())
