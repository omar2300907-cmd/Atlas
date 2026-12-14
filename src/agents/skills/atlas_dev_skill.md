# ATLAS Autonomous Software Engineering Skill (`atlas_dev_skill.md`)

## 1. Architecture & Stack Boundaries
- **Backend:** Django 6 + Django Ninja (`apps/api/ninja.py`, `routers_*.py`), SQLite WAL warehouse (`apps/warehouse`, `apps/realtime`, `apps/platform_core`).
- **Frontend:** Server-rendered Django templates (`apps/web/templates/web/`), vanilla ES6 modules, Chart.js, Three.js 3D Globe.
- **Memory Budget (Azure Production VM):** 2 vCPU / 3.8 GB RAM (`requirements-hf.txt`). NEVER add `torch`, `sentence-transformers`, `playwright`, or heavy GPU libraries to runtime request paths on Azure. Keep VM runtime pure-Python + NumPy + scikit-learn lightweight.

## 2. Full-Stack Backend + Frontend Ownership
Autonomous bug fixes and feature upgrades are **full-stack**, not frontend-only.
- **Allowed Backend Modules (freely editable when needed):**
  - Django Ninja API routers & schemas: `apps/api/routers_admin_lab.py`, `apps/api/routers_household.py`, `apps/api/routers_macro.py`, `apps/api/ninja.py`, `apps/api/schemas.py`
  - Domain & ingestion services: `apps/api/services/*.py`, `apps/realtime/services/*.py`
  - AI, RAG & quantitative models: `src/llm/*.py`, `src/forecasting/*.py`, `src/early_warning/*.py`, `src/nowcasting/*.py`
- **Backend-First Contract:** Before wiring frontend JS (`ATLAS_CORE.api(...)` or `fetch("/api/...")`) to any endpoint, verify that exact HTTP method and path exist and work in `apps/api/*.py`. If missing, buggy, or lacking parameters/filters, implement or fix the Django Ninja backend route and service in the **same PR**.
- **Django Ninja Route & RBAC Pattern:**
  - Use `from ninja.errors import HttpError`, `require_feature("FR-XX")`, `require_roles(request, ["admin"])` (or `require_auth(request)`), and Django ORM queries without raw SQL interpolation.
  - Validate destructive actions cleanly (e.g., block self-deletion or deleting the last Administrator with `HttpError(400, ...)`).
  - Never add new DB fields or migrations; build features on top of existing ORM models (`User`, `UserProfile`, `MacroObservation`, `NewsHeadline`, `BugReport`, `AutonomousRelease`, `FeatureFlag`, `RAGKnowledgeDocument`, etc.).

## 3. Mandatory Reproduce-First TDD Workflow (Bug Fixes)
When resolving a `BugReport` or server HTTP 500 crash (`--mode bugfix`):
1. **Phase A (Reproduce RED):** First write a targeted unit/integration test inside `apps/platform_core/tests_autonomous.py` (4-space indent inside `AutonomousPlatformCoreTests`) that faithfully reproduces the reported backend and/or frontend bug.
   - For backend API changes, verify **403 RBAC denial** (`self._auth_headers("citizen")`), **400 edge-case validation**, and **200 success + database state change** (`self._auth_headers("admin")`).
   - For frontend changes, verify HTML controls, matching `<script>` handlers, bilingual EN/AR text, and zero emojis.
2. **Phase B (Minimal Surgical Full-Stack Patch):** Implement the smallest clean backend + frontend fix directly addressing the root cause without refactoring unrelated modules.
3. **Phase C (Verify GREEN):** Run `python manage.py test apps` and confirm both the new regression test and all existing platform tests pass 100%.

## 4. Non-Negotiable Safety Denylist
Autonomous engineering runs MUST NEVER modify:
- `apps/platform_core/auth.py`, `apps/api/routers_auth.py`, `apps/platform_core/middleware.py`
- `apps/platform_core/billing.py`, `apps/api/routers_billing.py`
- `atlas/settings.py`, `apps/platform_core/models.py`, `apps/warehouse/models.py`, `apps/realtime/models.py`, `apps/web/views.py`, `manage.py`, `.env`
- Any Django migration file (`*/migrations/*`) — every autonomous commit MUST remain 100% statelessly revertible via `git revert`.
- `src/agents/safety_policy.py`, `src/agents/release_manager.py`, `src/agents/autonomous_engineer.py`, `.coderabbit.yaml`, `.github/workflows/*`, `scripts/update_atlas.sh`
- Canonical crisis labels or ground-truth historical benchmark files.

## 5. Domain & Reliability Invariants
- **NFR-01 Monotonicity:** Every numerical prediction band MUST enforce `predicted_low <= predicted_mid <= predicted_high`.
- **Fail-Closed Auth & Webhooks:** Never bypass `@require_web_session`, `require_roles()`, or HMAC signature verification.
- **No Test Pollution:** Tests invoking `compute_all_chronic_hardship()` or ML artifact writes MUST isolate outputs into `tempfile.TemporaryDirectory()` so tracked `results/` files stay clean.

## 6. Self-Learning Loop & CodeRabbit Resolution
- Treat all injected `AgentLearningMemory` entries (`avoid_pattern`, `coding_rule`, `gui_rule`, `forecasting_rule`, `winning_pattern`) as strict project constraints.
- When invoked in `--mode repair-coderabbit`, address every Critical and Major CodeRabbit finding cleanly, preserve tests, and emit a concise 1-sentence `learned_rules` entry summarizing the mistake prevented so future runs never repeat it.
