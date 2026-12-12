"""
ATLAS Runtime 500 Error Capture Middleware
==========================================
Deduplicates unhandled Django server exceptions into critical BugReport rows
and queues priority-1 AutonomousRelease bug-fix dispatches without ever masking
the original exception or crashing request handling.
"""
from datetime import timedelta
import traceback

from django.utils import timezone


class AtlasErrorCaptureMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        from django.core.exceptions import PermissionDenied, SuspiciousOperation
        from django.http import Http404
        from django.http.multipartparser import MultiPartParserError

        # Never treat expected 4xx HTTP exceptions as critical 500 crashes
        if isinstance(exception, (Http404, PermissionDenied, SuspiciousOperation, MultiPartParserError)):
            return None

        try:
            from apps.platform_core.models import BugReport
            from apps.api.routers_admin_lab import _resolve_bug_page_name
            from src.agents.release_manager import enqueue_bug_autofix

            # Use path only (strip raw query string to prevent dedup bypass & prompt injection)
            page_path = (request.path or "/")[:240]
            exc_name = exception.__class__.__name__
            title = f"HTTP 500 {exc_name} on {page_path}"[:200]
            cutoff = timezone.now() - timedelta(hours=24)

            existing = BugReport.objects.filter(
                reporter_username="System-Sentinel",
                page_path=page_path,
                title=title,
                created_at__gte=cutoff,
            ).first()
            if existing:
                return None

            tb_tail = "".join(traceback.format_exception(type(exception), exception, exception.__traceback__))[-1800:]
            bug = BugReport.objects.create(
                bug_id=BugReport.generate_next_bug_id(),
                reporter=None,
                reporter_username="System-Sentinel",
                reporter_email="",
                reporter_role="system",
                page_path=page_path,
                page_name=_resolve_bug_page_name(page_path),
                title=title,
                description=f"Unhandled {exc_name}: {str(exception)[:300]}\n\nTraceback tail:\n{tb_tail}",
                severity="critical",
                status="open",
                viewport="server-500",
                user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:240],
            )
            enqueue_bug_autofix(bug, force_admin=False)
        except Exception:
            pass
        return None
