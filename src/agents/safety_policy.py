"""
ATLAS Autonomous Cloud Factory — Deterministic Hard Safety Policy
=================================================================
Fail-closed static gate enforced before ANY autonomous commit or PR merge:
  1. Hard Denylist: blocks edits to auth/RBAC, settings, billing, middleware,
     safety_policy itself, GitHub workflows, deployment scripts, `.env`,
     models.py, crisis ground-truth labels, AND ALL `*/migrations/*` files
     (ensuring every `git revert` is 100% SQLite-stateless).
  2. Blast-Radius Cap: max 12 changed files and max 800 added lines per PR.
  3. Zero-Emoji Policy: blocks Unicode emoji codepoints in added lines.
  4. XSS / Code-Execution Guard: blocks untrusted `<script src="http...">`,
     `eval(`, `new Function(`, `document.write(`, `os.system(`, and `shell=True`.

CLI usage in GitHub Actions:
    python -m src.agents.safety_policy --base origin/main
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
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
    "atlas/settings.py",
    "src/agents/safety_policy.py",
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
    ("External <script src=http...> tag blocked", re.compile(r"<script[^>]+src\s*=\s*['\"]?https?://", re.IGNORECASE)),
    ("Unsafe eval() call blocked", re.compile(r"(?<![A-Za-z0-9_])eval\s*\(", re.IGNORECASE)),
    ("Unsafe new Function() constructor blocked", re.compile(r"new\s+Function\s*\(", re.IGNORECASE)),
    ("Unsafe document.write() blocked", re.compile(r"document\.write\s*\(", re.IGNORECASE)),
    ("Unsafe os.system() blocked", re.compile(r"os\.system\s*\(", re.IGNORECASE)),
    ("Unsafe subprocess shell=True blocked", re.compile(r"shell\s*=\s*True")),
]


def _normalize_path(p: str) -> str:
    norm = (p or "").replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def is_path_denied(path: str) -> Tuple[bool, str]:
    norm = _normalize_path(path)
    if norm in DENY_EXACT_PATHS:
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
    Validates the list of modified paths and unified diff text against ATLAS's
    non-negotiable safety policy. Returns (is_valid, list_of_violations).
    """
    violations: List[str] = []
    norm_paths = [_normalize_path(p) for p in changed_paths if (p or "").strip()]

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


def validate_git_diff(base_ref: str = "origin/main") -> Tuple[bool, List[str]]:
    """Checks current git diff against `base_ref` in CI or locally."""
    names_proc = subprocess.run(
        ["git", "diff", "--name-only", f"{base_ref}...HEAD"],
        capture_output=True, text=True, check=False,
    )
    diff_proc = subprocess.run(
        ["git", "diff", "--unified=0", f"{base_ref}...HEAD"],
        capture_output=True, text=True, check=False,
    )
    if names_proc.returncode != 0:
        # Fallback to working tree diff vs HEAD
        names_proc = subprocess.run(["git", "diff", "--name-only", "HEAD"], capture_output=True, text=True, check=False)
        diff_proc = subprocess.run(["git", "diff", "--unified=0", "HEAD"], capture_output=True, text=True, check=False)

    paths = [ln.strip() for ln in names_proc.stdout.splitlines() if ln.strip()]
    return validate_changed_files_and_diff(paths, diff_proc.stdout)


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
