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


def collect_repo_context(
    mode: str,
    payload: Dict[str, Any],
    repo_root: Optional[Path] = None,
    max_files: int = 5,
    max_chars_per_file: int = 8500,
) -> List[Dict[str, str]]:
    """
    Collects editable repository file contents relevant to the current task so the
    Cloud Engineer sees exact live source code and never patches blind.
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

    ctx: List[Dict[str, str]] = []
    for rel in candidates[:max_files]:
        fp = (root / rel).resolve()
        if fp.is_relative_to(root) and fp.is_file():
            content = fp.read_text(encoding="utf-8", errors="ignore")
            if len(content) > max_chars_per_file:
                content = content[:max_chars_per_file] + "\n... [truncated]"
            ctx.append({"path": rel, "content": content})

    tests_rel = "apps/platform_core/tests_autonomous.py"
    denied_t, _ = is_path_denied(tests_rel)
    tests_fp = (root / tests_rel).resolve()
    if not denied_t and tests_fp.is_relative_to(root) and tests_fp.is_file():
        t_lines = tests_fp.read_text(encoding="utf-8", errors="ignore").splitlines()
        tail = "\n".join(t_lines[-90:])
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
            "2. Include the minimal surgical code/template fix resolving the root cause.\n"
            "3. Never touch auth, RBAC, billing, settings, migrations, or workflows."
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
        "(or use action `append` for adding a new test method at the end of `tests_autonomous.py`).\n"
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
                continue
            old = abs_p.read_text(encoding="utf-8")
            sep = "" if (not old or old.endswith("\n")) else "\n"
            abs_p.write_text(old + sep + replacement + "\n", encoding="utf-8")
            files_written.append(rel)
        else:
            if not abs_p.exists():
                skipped_edits.append({"path": rel, "reason": "file_missing"})
                continue
            old = abs_p.read_text(encoding="utf-8")
            target = str(e.get("target") or "")
            if target and target in old:
                abs_p.write_text(old.replace(target, replacement, 1), encoding="utf-8")
                files_written.append(rel)
            else:
                skipped_edits.append({"path": rel, "reason": "target_snippet_not_found"})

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
    parser.add_argument("--mode", choices=["bugfix", "competitor-gui", "growth", "repair-coderabbit"], required=True)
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
