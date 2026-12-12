# ATLAS Autonomous Software Engineering Skill (`atlas_dev_skill.md`)

## 1. Architecture & Stack Boundaries
- **Backend:** Django 6 + Django Ninja (`apps/api/ninja.py`, `routers_*.py`), SQLite WAL warehouse (`apps/warehouse`, `apps/realtime`, `apps/platform_core`).
- **Frontend:** Server-rendered Django templates (`apps/web/templates/web/`), vanilla ES6 modules, Chart.js, Three.js 3D Globe.
- **Memory Budget (Azure Production VM):** 2 vCPU / 3.8 GB RAM (`requirements-hf.txt`). NEVER add `torch`, `sentence-transformers`, `playwright`, or heavy GPU libraries to runtime request paths on Azure. Keep VM runtime pure-Python + NumPy + scikit-learn lightweight.

## 2. Mandatory Reproduce-First TDD Workflow (Bug Fixes)
When resolving a `BugReport` or server HTTP 500 crash (`--mode bugfix`):
1. **Phase A (Reproduce RED):** First write a targeted unit/integration test inside `apps/platform_core/tests_autonomous.py` (or a dedicated test file under `apps/platform_core/`) that faithfully reproduces the reported bug or crash and fails on the unpatched code.
2. **Phase B (Minimal Surgical Patch):** Implement the smallest clean fix directly addressing the root cause without refactoring unrelated modules.
3. **Phase C (Verify GREEN):** Run `python manage.py test apps` and confirm both the new regression test and all existing platform tests pass 100%.

## 3. Non-Negotiable Safety Denylist
Autonomous engineering runs MUST NEVER modify:
- `apps/platform_core/auth.py`, `apps/api/routers_auth.py`, `apps/platform_core/middleware.py`
- `apps/platform_core/billing.py`, `apps/api/routers_billing.py`
- `atlas/settings.py`, `apps/platform_core/models.py`, `manage.py`, `.env`
- Any Django migration file (`*/migrations/*`) — every autonomous commit MUST remain 100% statelessly revertible via `git revert`.
- `src/agents/safety_policy.py`, `.coderabbit.yaml`, `.github/workflows/*`, `scripts/update_atlas.sh`
- Canonical crisis labels or ground-truth historical benchmark files.

## 4. Domain & Reliability Invariants
- **NFR-01 Monotonicity:** Every numerical prediction band MUST enforce `predicted_low <= predicted_mid <= predicted_high`.
- **Fail-Closed Auth & Webhooks:** Never bypass `@require_web_session`, `require_roles()`, or HMAC signature verification.
- **No Test Pollution:** Tests invoking `compute_all_chronic_hardship()` or ML artifact writes MUST isolate outputs into `tempfile.TemporaryDirectory()` so tracked `results/` files stay clean.

## 5. Self-Learning Loop & CodeRabbit Resolution
- Treat all injected `AgentLearningMemory` entries (`avoid_pattern`, `coding_rule`, `gui_rule`, `forecasting_rule`, `winning_pattern`) as strict project constraints.
- When invoked in `--mode repair-coderabbit`, address every Critical and Major CodeRabbit finding cleanly, preserve tests, and emit a concise 1-sentence `learned_rules` entry summarizing the mistake prevented so future runs never repeat it.
