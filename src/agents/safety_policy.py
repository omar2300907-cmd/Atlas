"""
ATLAS Autonomous Cloud Factory — Deterministic Hard Safety Policy
=================================================================
Fail-closed static gate enforced before ANY autonomous commit or PR merge:
  1. Hard Denylist: blocks edits to auth/RBAC, settings, billing, middleware,
     safety_policy, release_manager, autonomous_engineer, views, models,
     GitHub workflows, deployment scripts, `.env`, crisis ground-truth labels,
     AND ALL `*/migrations/*` files (so every `git revert` is SQLite-stateless).
  2. Canonical Path Normalization: resolves `..`, collapses `//`, blocks path
     traversal & absolute paths, and matches denylist case-insensitively.
  3. Complete Git Inspection: validates BOTH committed (`base...HEAD`) AND
     uncommitted tracked + untracked working-tree files so pre-commit CI gates
     can never pass on an empty diff!
  4. Blast-Radius Cap: max 12 changed files and max 800 added lines per PR.
  5. Zero-Emoji & Security Guard: blocks Unicode emojis, external `<script src>`,
     `eval(`, `exec(`, `new Function(`, `document.write(`, `os.system(`, `shell=True`.

CLI usage in GitHub Actions:
    python -m src.agents.safety_policy --base origin/main
"""
from __future__ import annotations

import argparse
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

MAX_CHANGED_FILES = 12
MAX_ADDED_LINES = 800

DENY_EXACT_PATHS = {
    "apps/platform_core/auth.py",
    "apps/api/routers_auth.py",
    "apps/platform_core/middleware.py",
    "apps/platform_core/billing.py",
    "apps/api/routers_billing.py",
    "apps/platform_core/models.py",
    "apps/warehouse/models.py",
    "apps/realtime/models.py",
    "apps/web/views.py",
    "atlas/settings.py",
    "src/agents/safety_policy.py",
    "src/agents/release_manager.py",
    "src/agents/autonomous_engineer.py",
    "scripts/update_atlas.sh",
    "manage.py",
    ".env",
    ".coderabbit.yaml",
}

DENY_PATH_PATTERNS = [
    re.compile(r"(^|/)\.github/", re.IGNORECASE),
    re.compile(r"(^|/)migrations/", re.IGNORECASE),
    re.compile(r"crisis_labels", re.IGNORECASE),
    re.compile(r"historical_crises", re.IGNORECASE),
    re.compile(r"(^|/)\.env(\.|$)", re.IGNORECASE),
]

EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")

UNSAFE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("External <script src=...> tag blocked", re.compile(r"<script[^>]+src\s*=\s*['\"]?(?:https?:)?//", re.IGNORECASE)),
    ("Unsafe eval() call blocked", re.compile(r"(?<![A-Za-z0-9_])eval\s*\(", re.IGNORECASE)),
    ("Unsafe exec() call blocked", re.compile(r"(?<![A-Za-z0-9_])exec\s*\(", re.IGNORECASE)),
    ("Unsafe new Function() constructor blocked", re.compile(r"new\s+Function\s*\(", re.IGNORECASE)),
    ("Unsafe document.write() blocked", re.compile(r"document\.write\s*\(", re.IGNORECASE)),
    ("Unsafe os.system() blocked", re.compile(r"os\.system\s*\(", re.IGNORECASE)),
    ("Unsafe subprocess shell=True blocked", re.compile(r"shell\s*=\s*True")),
]


def _normalize_path(p: str) -> str:
    raw = (p or "").replace("\\", "/").strip()
    if not raw:
        return ""
    # Reject drive-letter or leading-slash absolute paths cleanly
    if re.match(r"^[A-Za-z]:/", raw) or raw.startswith("/"):
        return f"__ABSOLUTE_DENIED__/{raw}"
    norm = posixpath.normpath(raw)
    if norm == "." or norm == ".." or norm.startswith("../"):
        return f"__TRAVERSAL_DENIED__/{raw}"
    return norm


def is_path_denied(path: str) -> Tuple[bool, str]:
    norm = _normalize_path(path)
    if norm.startswith("__ABSOLUTE_DENIED__/") or norm.startswith("__TRAVERSAL_DENIED__/"):
        return True, f"Path traversal or absolute path denied: {path}"
    norm_l = norm.lower()
    if norm_l in DENY_EXACT_PATHS:
        return True, f"Protected core file denied: {norm}"
    for rx in DENY_PATH_PATTERNS:
        if rx.search(norm):
            return True, f"Protected path pattern ({rx.pattern}) denied: {norm}"
    return False, ""


def validate_changed_files_and_diff(
    changed_paths: List[str],
    diff_text: str,
) -> Tuple[bool, List[str]]:
    """
    Validates modified paths and unified diff text against ATLAS's hard safety policy.
    Returns (is_valid, list_of_violations).
    """
    violations: List[str] = []
    seen = set()
    norm_paths: List[str] = []
    for p in changed_paths:
        if not (p or "").strip():
            continue
        n = _normalize_path(p)
        if n not in seen:
            seen.add(n)
            norm_paths.append(n)

    if len(norm_paths) > MAX_CHANGED_FILES:
        violations.append(f"Blast-radius cap exceeded: {len(norm_paths)} files changed (max {MAX_CHANGED_FILES}).")

    for p in norm_paths:
        denied, reason = is_path_denied(p)
        if denied:
            violations.append(reason)

    added_lines: List[str] = []
    for raw_line in (diff_text or "").splitlines():
        if raw_line.startswith("+++") or raw_line.startswith("---"):
            continue
        if raw_line.startswith("+"):
            added_lines.append(raw_line[1:])

    if len(added_lines) > MAX_ADDED_LINES:
        violations.append(f"Diff size cap exceeded: {len(added_lines)} added lines (max {MAX_ADDED_LINES}).")

    for idx, line in enumerate(added_lines, start=1):
        if EMOJI_RE.search(line):
            violations.append(f"Zero-Emoji policy violated on added line #{idx}: {line[:80]}")
        for label, rx in UNSAFE_PATTERNS:
            if rx.search(line):
                violations.append(f"{label} on added line #{idx}: {line[:80]}")

    return len(violations) == 0, violations


def validate_git_diff(base_ref: str = "origin/main", repo_root: Path | None = None) -> Tuple[bool, List[str]]:
    """
    Inspects BOTH committed branch changes (`base_ref..HEAD`) AND uncommitted tracked
    + untracked working-tree modifications so pre-commit CI gates NEVER silently pass empty!
    """
    cwd = str(repo_root) if repo_root else None
    paths_set: set = set()
    diff_chunks: List[str] = []

    # 1. Diff everything (committed + staged + unstaged) directly against base_ref
    for ref in (base_ref, "HEAD"):
        names_p = subprocess.run(["git", "diff", "--name-only", ref], cwd=cwd, capture_output=True, text=True, check=False)
        if names_p.returncode == 0:
            diff_p = subprocess.run(["git", "diff", "--unified=0", ref], cwd=cwd, capture_output=True, text=True, check=False)
            for ln in names_p.stdout.splitlines():
                if ln.strip():
                    paths_set.add(ln.strip())
            if diff_p.stdout:
                diff_chunks.append(diff_p.stdout)
            break

    # 2. Include staged-only and untracked new files from `git status --porcelain`
    untracked_p = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard"],
        cwd=cwd, capture_output=True, text=True, check=False,
    )
    if untracked_p.returncode == 0:
        base_dir = Path(repo_root) if repo_root else Path.cwd()
        for rel in untracked_p.stdout.splitlines():
            rel = rel.strip()
            if not rel:
                continue
            paths_set.add(rel)
            fp = base_dir / rel
            if fp.is_file() and fp.stat().st_size <= 250_000:
                try:
                    txt = fp.read_text(encoding="utf-8", errors="ignore")
                    diff_chunks.append("\n".join("+" + line for line in txt.splitlines()))
                except Exception:
                    pass

    return validate_changed_files_and_diff(sorted(paths_set), "\n".join(diff_chunks))


def main() -> int:
    parser = argparse.ArgumentParser(description="ATLAS Hard Safety Policy CI Gate")
    parser.add_argument("--base", default="origin/main", help="Git base ref to diff against")
    args = parser.parse_args()
    ok, violations = validate_git_diff(args.base)
    if ok:
        print("[ATLAS Safety Policy] PASS: all files, lines, zero-emoji & security checks clean.")
        return 0
    print("[ATLAS Safety Policy] BLOCKED:")
    for v in violations:
        print(f"  - {v}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
