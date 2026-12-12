"""
ATLAS Live Production Smoke Check Sentinel
==========================================
Runs immediately after every Azure VM deploy (inside deploy-azure-vm.yml).
Verifies critical public health, pricing availability, AND strict auth gating
on private workspaces without following redirects. Exits 0 on 100% PASS, 1 on failure
(triggering automatic `git revert --no-edit HEAD` + redeploy).
"""
from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from typing import Callable, Dict, List, Optional, Tuple


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _default_fetcher(url: str, timeout: float = 12.0) -> Tuple[int, str, Dict[str, str]]:
    opener = urllib.request.build_opener(_NoRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": "ATLAS-SmokeSentinel/1.0"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return int(resp.status), body, hdrs
    except urllib.error.HTTPError as err:
        body = ""
        try:
            body = err.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        hdrs = {k.lower(): v for k, v in (err.headers.items() if err.headers else [])}
        return int(err.code), body, hdrs


def run_smoke_checks(
    base_url: str,
    fetcher: Optional[Callable[[str], Tuple[int, str, Dict[str, str]]]] = None,
) -> Tuple[bool, List[str]]:
    """Executes all live HTTP health, public-page, and auth-gate assertions."""
    base = (base_url or "https://atlasecon.tech").rstrip("/")
    fetch = fetcher or _default_fetcher
    errors: List[str] = []

    # 1. Public health endpoint must return 200 and report healthy
    try:
        code, body, _ = fetch(f"{base}/api/health")
        if code != 200 or "healthy" not in body.lower():
            errors.append(f"/api/health failed: HTTP {code}")
    except Exception as exc:
        errors.append(f"/api/health unreachable: {exc}")

    # 2. Public pages & public billing catalog must return 200
    for pub_path in ("/", "/pricing/", "/api/billing/plans"):
        try:
            code, _, _ = fetch(f"{base}{pub_path}")
            if code != 200:
                errors.append(f"Public route {pub_path} returned HTTP {code} (expected 200)")
        except Exception as exc:
            errors.append(f"Public route {pub_path} unreachable: {exc}")

    # 3. Authenticated workspaces MUST stay strictly gated (302 -> /?auth_required=1)
    for gated_path in ("/app/", "/globe/", "/admin-panel/"):
        try:
            code, _, hdrs = fetch(f"{base}{gated_path}")
            loc = hdrs.get("location", "") or hdrs.get("Location", "")
            if code != 302 or "auth_required=1" not in loc:
                errors.append(f"Auth gate failed on {gated_path}: HTTP {code} Location='{loc}'")
        except Exception as exc:
            errors.append(f"Gated route {gated_path} unreachable: {exc}")

    return len(errors) == 0, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="ATLAS Post-Deploy Live Smoke Check Sentinel")
    parser.add_argument("--url", default="https://atlasecon.tech", help="Live base URL to verify")
    args = parser.parse_args()
    ok, errors = run_smoke_checks(args.url)
    if ok:
        print(f"[ATLAS Smoke Sentinel] PASS: all live health, pricing & auth-gate checks verified on {args.url}.")
        return 0
    print(f"[ATLAS Smoke Sentinel] FAILED on {args.url}:")
    for err in errors:
        print(f"  - {err}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
