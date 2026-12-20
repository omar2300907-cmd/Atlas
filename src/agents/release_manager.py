"""
ATLAS Autonomous Release Manager, Self-Learning Memory & Cloud Factory Bridge
=============================================================================
Coordinates:
  - Fail-closed HMAC-SHA256 verification for GitHub Actions <-> Azure callbacks
  - Trusted-source BugReport auto-dispatch (System-Sentinel 500s + verified non-guest users)
  - Priority queuing & daily PR budget enforcement
  - Unified 1-click idempotent Revert (instant FeatureFlag kill-switch + DB/ML or Git revert)
  - Durable AgentLearningMemory self-learning loop (records lessons from reverts, CodeRabbit,
    forecast misses, and winning experiments so future agent cycles improve continuously)
"""
from datetime import timedelta
import hashlib
import hmac
from typing import Any, Dict, List, Optional

import requests
from django.conf import settings
from django.utils import timezone
from ninja.errors import HttpError

from apps.platform_core.models import (
    AgentLearningMemory,
    AutonomousRelease,
    BugReport,
    FeatureFlag,
)


def verify_internal_hmac(request) -> None:
    """
    Fail-closed HMAC-SHA256 signature verification for /api/internal/* endpoints.
    Rejects with HTTP 403 if ATLAS_AUTOMATION_SECRET is empty or signature mismatches.
    """
    secret = (getattr(settings, "ATLAS_AUTOMATION_SECRET", "") or "").strip()
    if not secret:
        raise HttpError(403, "Automation webhook secret is not configured.")

    raw_sig = (
        request.headers.get("X-Atlas-Signature", "")
        or request.META.get("HTTP_X_ATLAS_SIGNATURE", "")
    ).strip()
    if raw_sig.startswith("sha256="):
        raw_sig = raw_sig[7:].strip()
    if not raw_sig:
        raise HttpError(403, "Missing X-Atlas-Signature header.")

    body = request.body or b""
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(raw_sig.lower(), expected.lower()):
        raise HttpError(403, "Invalid X-Atlas-Signature.")


def record_agent_learning(
    agent_name: str,
    lesson_type: str,
    outcome: str,
    lesson_text: str,
    scope_key: str = "global",
    evidence_ref: str = "",
    confidence_score: float = 0.85,
) -> Optional[AgentLearningMemory]:
    """Stores a deduplicated, durable self-learning lesson for future agent cycles."""
    clean = " ".join((lesson_text or "").strip().split())[:600]
    if len(clean) < 10:
        return None
    existing = AgentLearningMemory.objects.filter(
        lesson_type=lesson_type,
        scope_key=(scope_key or "global")[:120],
        lesson_text__iexact=clean,
    ).first()
    if existing:
        existing.confidence_score = min(1.0, round(max(existing.confidence_score, confidence_score) + 0.03, 2))
        existing.is_active = True
        existing.save(update_fields=["confidence_score", "is_active", "updated_at"])
        return existing

    return AgentLearningMemory.objects.create(
        agent_name=(agent_name or "ATLAS-Director")[:64],
        lesson_type=lesson_type,
        outcome=(outcome or "recorded")[:40],
        scope_key=(scope_key or "global")[:120],
        lesson_text=clean,
        evidence_ref=(evidence_ref or "")[:120],
        confidence_score=max(0.1, min(1.0, float(confidence_score))),
        is_active=True,
    )


def get_relevant_agent_learnings(
    scope_key: Optional[str] = None,
    lesson_types: Optional[List[str]] = None,
    limit: int = 12,
    mark_applied: bool = False,
) -> List[Dict[str, Any]]:
    """Retrieves highest-confidence learned rules (prioritizing matching scope + global avoid_patterns)."""
    from django.db.models import F

    qs = AgentLearningMemory.objects.filter(is_active=True)
    if lesson_types:
        qs = qs.filter(lesson_type__in=lesson_types)

    rows = list(qs.order_by("-confidence_score", "-created_at")[: max(limit * 3, 30)])
    if scope_key:
        sk = scope_key.strip().lower()
        rows.sort(
            key=lambda m: (
                0 if (m.scope_key.lower() == sk or m.lesson_type == "avoid_pattern") else 1,
                -m.confidence_score,
            )
        )
    chosen = rows[:limit]
    if mark_applied and chosen:
        chosen_ids = [m.id for m in chosen]
        AgentLearningMemory.objects.filter(id__in=chosen_ids).update(times_applied=F("times_applied") + 1)
        for m in chosen:
            m.times_applied = int(m.times_applied or 0) + 1
    return [
        {
            "id": m.id,
            "agent_name": m.agent_name,
            "lesson_type": m.lesson_type,
            "outcome": m.outcome,
            "scope_key": m.scope_key,
            "lesson_text": m.lesson_text,
            "evidence_ref": m.evidence_ref,
            "confidence_score": round(float(m.confidence_score), 2),
            "times_applied": int(m.times_applied or 0),
            "created_at": m.created_at.isoformat(),
        }
        for m in chosen
    ]


def dispatch_github_workflow(event_type: str, client_payload: Dict[str, Any]) -> bool:
    """Dispatches a GitHub Actions repository_dispatch event when GITHUB_DISPATCH_TOKEN is configured."""
    token = (getattr(settings, "GITHUB_DISPATCH_TOKEN", "") or "").strip()
    repo = (getattr(settings, "GITHUB_REPO", "") or "omar2300907-cmd/Atlas").strip()
    if not token or not repo:
        return False
    try:
        resp = requests.post(
            f"https://api.github.com/repos/{repo}/dispatches",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json={"event_type": event_type, "client_payload": client_payload},
            timeout=8,
        )
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False


def _bug_is_trusted_for_auto_dispatch(bug: BugReport) -> bool:
    if bug.reporter_username == "System-Sentinel" and bug.reporter_role == "system":
        return True
    if bug.reporter_id is None:
        return False
    prof = getattr(bug.reporter, "atlas_profile", None)
    if prof is None:
        return False
    if prof.is_guest:
        return False
    return bool(prof.email_verified or bug.reporter.is_superuser or prof.role == "admin")


def enqueue_bug_autofix(bug: BugReport, force_admin: bool = False) -> Optional[AutonomousRelease]:
    """
    Queues an autonomous bug-fix release for trusted sources (System-Sentinel 500s,
    verified non-guest accounts, or explicit Admin 1-click dispatch).
    Never auto-dispatches anonymous or 60s guest submissions.
    """
    if not force_admin and not _bug_is_trusted_for_auto_dispatch(bug):
        return None

    existing = AutonomousRelease.objects.filter(
        source_bug=bug,
        status__in=["queued", "building", "reviewing", "deployed"],
    ).first()
    if existing:
        return existing

    sev_prio = {"critical": 1, "high": 2, "medium": 3, "low": 4}
    prio = 1 if bug.reporter_username == "System-Sentinel" else sev_prio.get(bug.severity, 3)

    rel = AutonomousRelease.objects.create(
        release_id=AutonomousRelease.generate_next_id(),
        category="bug_fix",
        priority=prio,
        source_bug=bug,
        title=f"Auto-Fix {bug.bug_id}: {bug.title}"[:240],
        summary=f"Page: {bug.page_name} ({bug.page_path}) | {bug.description[:400]}",
        status="queued",
    )

    # Check daily PR budget before immediately dispatching to GitHub Actions
    cap = int(getattr(settings, "ATLAS_MAX_AUTO_BUGFIX_PER_DAY", 2))
    since = timezone.now() - timedelta(hours=24)
    active_today = AutonomousRelease.objects.filter(
        category="bug_fix",
        status__in=["building", "reviewing", "deployed"],
        created_at__gte=since,
    ).count()
    if active_today < cap:
        sent = dispatch_github_workflow(
            "atlas-auto-bugfix",
            {
                "release_id": rel.release_id,
                "bug_id": bug.bug_id,
                "page_path": bug.page_path,
                "page_name": bug.page_name,
                "title": bug.title,
                "description": bug.description[:1500],
                "severity": bug.severity,
            },
        )
        if sent:
            rel.status = "building"
            rel.save(update_fields=["status", "updated_at"])
    return rel


def enqueue_engineering_task(
    category: str,
    title: str,
    summary: str,
    priority: int = 4,
    feature_flag_key: str = "",
) -> AutonomousRelease:
    """Queues a Competitor GUI or Growth engineering task in the priority ledger."""
    rel = AutonomousRelease.objects.create(
        release_id=AutonomousRelease.generate_next_id(),
        category=category if category in dict(AutonomousRelease.CATEGORY_CHOICES) else "gui_upgrade",
        priority=max(1, min(4, int(priority))),
        title=title[:240],
        summary=summary[:1500],
        feature_flag_key=feature_flag_key[:80],
        status="queued",
    )
    return rel


def drain_queued_releases() -> int:
    """Dispatches highest-priority queued releases within daily/3-day PR budgets."""
    now = timezone.now()
    dispatched = 0

    bug_cap = int(getattr(settings, "ATLAS_MAX_AUTO_BUGFIX_PER_DAY", 2))
    bugs_active = AutonomousRelease.objects.filter(
        category="bug_fix",
        status__in=["building", "reviewing", "deployed"],
        created_at__gte=now - timedelta(hours=24),
    ).count()
    if bugs_active < bug_cap:
        for rel in AutonomousRelease.objects.filter(category="bug_fix", status="queued").order_by("priority", "created_at")[: max(0, bug_cap - bugs_active)]:
            b = rel.source_bug
            payload = {
                "release_id": rel.release_id,
                "bug_id": b.bug_id if b else "",
                "page_path": b.page_path if b else "/",
                "page_name": b.page_name if b else "ATLAS",
                "title": rel.title,
                "description": (b.description if b else rel.summary)[:1500],
                "severity": b.severity if b else "medium",
            }
            if dispatch_github_workflow("atlas-auto-bugfix", payload):
                rel.status = "building"
                rel.save(update_fields=["status", "updated_at"])
                dispatched += 1

    gui_cap = int(getattr(settings, "ATLAS_MAX_AUTO_GUI_PER_3DAYS", 1))
    gui_active = AutonomousRelease.objects.filter(
        category__in=["gui_upgrade", "competitor_feature", "growth_monetization"],
        status__in=["building", "reviewing", "deployed"],
        created_at__gte=now - timedelta(days=3),
    ).count()
    if gui_active < gui_cap:
        for rel in AutonomousRelease.objects.filter(
            category__in=["gui_upgrade", "competitor_feature", "growth_monetization"],
            status="queued",
        ).order_by("priority", "created_at")[: max(0, gui_cap - gui_active)]:
            ev = "atlas-growth-upgrade" if rel.category == "growth_monetization" else "atlas-competitor-gui"
            if dispatch_github_workflow(ev, {"release_id": rel.release_id, "title": rel.title, "summary": rel.summary}):
                rel.status = "building"
                rel.save(update_fields=["status", "updated_at"])
                dispatched += 1

    return dispatched


def revert_autonomous_release(release: AutonomousRelease, admin_user=None) -> str:
    """
    Idempotent, concurrency-safe 1-click Revert for any AutonomousRelease:
      - Uses atomic row lock (`select_for_update`) so double-clicks cannot dispatch duplicate reverts
      - Rejects if already reverted/auto_reverted (no duplicate rollback or Git dispatch)
      - Instantly disables linked FeatureFlag (<1s kill-switch)
      - Reverts local DB/RAG/ML snapshot OR dispatches GitHub atlas-revert-release workflow
      - Records an avoid_pattern lesson in AgentLearningMemory so agents never repeat it!
    """
    from django.db import transaction

    with transaction.atomic():
        locked = (
            AutonomousRelease.objects.select_for_update()
            .select_related("source_bug")
            .filter(id=release.id)
            .first()
        )
        if not locked:
            raise ValueError(f"Release {release.release_id} not found.")
        if locked.status in ("reverted", "auto_reverted"):
            raise ValueError(f"Release {locked.release_id} was already reverted.")
        if locked.status not in ("deployed", "reviewing", "building", "queued"):
            raise ValueError(f"Release {locked.release_id} in status '{locked.status}' cannot be reverted.")

        notes: List[str] = []
        if locked.feature_flag_key:
            FeatureFlag.objects.filter(key=locked.feature_flag_key).update(is_enabled=False)
            notes.append(f"Disabled feature flag '{locked.feature_flag_key}' immediately.")

        snap = locked.rollback_snapshot or {}
        snap_kind = snap.get("kind")
        dispatch_commit = ""
        if snap_kind == "ml_checkpoint" and snap.get("checkpoint_dir"):
            from pathlib import Path
            from src.mlops.retrain_gate import restore_ml_checkpoint
            restored = restore_ml_checkpoint(Path(snap["checkpoint_dir"]), Path(snap.get("target_dir") or settings.BASE_DIR / "results"))
            notes.append(f"Restored {restored} ML champion artifact(s) from checkpoint.")
        elif snap_kind == "rag_corridor":
            from apps.platform_core.models import RAGKnowledgeDocument
            deleted = 0
            if snap.get("created_doc_keys"):
                deleted, _ = RAGKnowledgeDocument.objects.filter(doc_key__in=snap["created_doc_keys"]).delete()
            restored_cnt = 0
            for row in (snap.get("updated_docs") or []):
                restored_cnt += RAGKnowledgeDocument.objects.filter(doc_key=row["doc_key"]).update(
                    content_en=row.get("content_en", ""),
                    content_ar=row.get("content_ar", ""),
                )
            notes.append(f"Reverted Living RAG corridor sync ({deleted} removed, {restored_cnt} restored).")
        elif locked.commit_sha:
            dispatch_commit = locked.commit_sha
        else:
            notes.append("Cancelled queued/local release cleanly.")

        if locked.source_bug_id:
            BugReport.objects.filter(id=locked.source_bug_id, status="solved").update(
                status="open",
                admin_note=f"Reopened after Admin reverted {locked.release_id}.",
            )

        locked.status = "reverted"
        locked.reverted_by = admin_user
        locked.reverted_at = timezone.now()
        locked.save(update_fields=["status", "reverted_by", "reverted_at", "updated_at"])

    # Dispatch external git revert workflow AFTER releasing DB transaction lock
    if dispatch_commit:
        dispatched = dispatch_github_workflow(
            "atlas-revert-release",
            {
                "release_id": locked.release_id,
                "commit_sha": dispatch_commit,
                "title": locked.title,
            },
        )
        notes.append(
            f"Dispatched automated git revert workflow for commit {dispatch_commit[:10]}."
            if dispatched
            else f"Marked commit {dispatch_commit[:10]} reverted (configure GITHUB_DISPATCH_TOKEN to auto-push git revert)."
        )

    msg = " ".join(notes)
    AutonomousRelease.objects.filter(id=locked.id).update(revert_result=msg)
    release.status = "reverted"
    release.reverted_by = admin_user
    release.reverted_at = locked.reverted_at
    release.revert_result = msg

    # Durable Self-Learning: remember why this release was reverted!
    record_agent_learning(
        agent_name="ATLAS-Director",
        lesson_type="avoid_pattern",
        outcome="reverted",
        scope_key=(locked.source_bug.page_path if locked.source_bug_id else locked.category),
        lesson_text=f"Admin reverted {locked.release_id} ({locked.title}): avoid repeating this change pattern without narrower scope or clearer verification.",
        evidence_ref=locked.release_id,
        confidence_score=0.95,
    )
    return msg


def approve_autonomous_release(release: AutonomousRelease, admin_user=None) -> str:
    """
    Idempotent, concurrency-safe 1-click Admin Approval for a pending AutonomousRelease PR:
      - Acquires an atomic row lock so double-clicks never dispatch duplicate merges
      - Requires an open PR number and status in ('needs_review', 'reviewing')
      - Dispatches `atlas-approve-release` GitHub Actions workflow to squash-merge, deploy to Azure VM,
        run live smoke checks, and deliver the deployed HMAC callback.
    """
    from django.db import transaction

    with transaction.atomic():
        locked = (
            AutonomousRelease.objects.select_for_update()
            .select_related("source_bug")
            .filter(id=release.id)
            .first()
        )
        if not locked:
            raise ValueError(f"Release {release.release_id} not found.")
        if not locked.pr_number:
            raise ValueError(f"Release {locked.release_id} has no Pull Request to merge.")
        if locked.status not in ("needs_review", "reviewing"):
            raise ValueError(f"Release {locked.release_id} in status '{locked.status}' cannot be approved.")

        actor = admin_user.username if admin_user else "admin"
        locked.status = "building"
        locked.coderabbit_summary = f"Approved by Admin ({actor}) for squash-merge & live deploy."
        locked.save(update_fields=["status", "coderabbit_summary", "updated_at"])
        pr_num = int(locked.pr_number)
        rel_id = locked.release_id
        rel_title = locked.title

    dispatched = dispatch_github_workflow(
        "atlas-approve-release",
        {"release_id": rel_id, "pr_number": pr_num, "title": rel_title},
    )
    if dispatched:
        msg = f"Dispatched 1-click Approve & Deploy workflow for {rel_id} (PR #{pr_num}). Live site will update in ~45 seconds."
    else:
        AutonomousRelease.objects.filter(id=release.id).update(status="needs_review")
        release.status = "needs_review"
        raise ValueError("Could not dispatch GitHub approve workflow (check GITHUB_DISPATCH_TOKEN in .env).")

    release.status = "building"
    return msg


def cancel_autonomous_release(release: AutonomousRelease, admin_user=None) -> str:
    """
    Idempotent, concurrency-safe 1-click Admin No / Cancel for a pending AutonomousRelease PR:
      - Acquires an atomic row lock so double-clicks never dispatch duplicate PR closures
      - Marks the release cancelled/reverted cleanly without adding any commit to main
      - Dispatches `atlas-cancel-release` GitHub Actions event to close the PR & delete its branch
      - Records an avoid_pattern lesson in AgentLearningMemory so future runs learn from the rejection.
    """
    from django.db import transaction

    with transaction.atomic():
        locked = (
            AutonomousRelease.objects.select_for_update()
            .select_related("source_bug")
            .filter(id=release.id)
            .first()
        )
        if not locked:
            raise ValueError(f"Release {release.release_id} not found.")
        if locked.status not in ("needs_review", "reviewing", "queued"):
            raise ValueError(f"Release {locked.release_id} in status '{locked.status}' cannot be cancelled.")

        actor = admin_user.username if admin_user else "admin"
        pr_num = int(locked.pr_number) if locked.pr_number else None
        rel_id = locked.release_id
        rel_title = locked.title
        rel_branch = locked.git_branch or ""
        scope_key = locked.source_bug.page_path if locked.source_bug_id else locked.category

        locked.status = "reverted"
        locked.reverted_by = admin_user
        locked.reverted_at = timezone.now()
        locked.coderabbit_summary = f"Cancelled by Admin ({actor}) — Pull Request closed without merging."
        locked.revert_result = (
            f"Cancelled by Admin ({actor}); PR #{pr_num} closed without merging."
            if pr_num
            else f"Cancelled by Admin ({actor}) before merge."
        )
        locked.save(update_fields=["status", "reverted_by", "reverted_at", "coderabbit_summary", "revert_result", "updated_at"])

    dispatched = False
    if pr_num:
        dispatched = dispatch_github_workflow(
            "atlas-cancel-release",
            {
                "release_id": rel_id,
                "pr_number": pr_num,
                "git_branch": rel_branch,
                "title": rel_title,
            },
        )

    msg = (
        f"Cancelled {rel_id} and dispatched GitHub PR #{pr_num} closure."
        if (pr_num and dispatched)
        else (f"Cancelled {rel_id} (PR #{pr_num} closed locally)." if pr_num else f"Cancelled {rel_id}.")
    )
    AutonomousRelease.objects.filter(id=locked.id).update(revert_result=msg)
    release.status = locked.status
    release.reverted_by = admin_user
    release.reverted_at = locked.reverted_at
    release.coderabbit_summary = locked.coderabbit_summary
    release.revert_result = msg

    record_agent_learning(
        agent_name="ATLAS-Director",
        lesson_type="avoid_pattern",
        outcome="reverted",
        scope_key=scope_key,
        lesson_text=f"Admin rejected/cancelled {rel_id} ({rel_title}) before merge: re-check exact user requirement and avoid repeating this rejected patch.",
        evidence_ref=rel_id,
        confidence_score=0.90,
    )
    return msg
