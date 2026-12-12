# ATLAS Autonomous Self-Evolving Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade ATLAS into a 7-pillar autonomous, self-healing, self-researching economic intelligence platform with zero `Pending Advisory` queue, Living Hybrid RAG, Multi-Horizon (Hourly/Daily/Monthly/MIDAS Real-Time GDP) Forecasting + News-vs-Reality Truth Verification, Quant Research Scientist (arXiv/OpenAlex), Graduation-Safe Stripe Subscriptions, and a GitHub Actions + CodeRabbit Cloud Engineer Factory with 1-click Revert.

**Architecture:** Split-Brain Student-Pack Cloud Factory (Approach B). The 2-vCPU / 3.8 GB Azure VM runs lightweight 24/7 data sync, memory-safe BM25 + precomputed 384-d cosine Living Hybrid RAG, multi-horizon fast forecasting, News-vs-Reality verification, 500/Sentry error capture, and a unified 2-tab Admin Mission Control with Feature Flags and 1-click Revert. Free 7 GB GitHub Actions runners execute heavy ML retraining, arXiv/OpenAlex challenger tournaments, Playwright 375px/RTL visual checks, competitor GUI engineering (via free GitHub Models API), fail-closed CodeRabbit PR reviews, and post-deploy live smoke checks with automatic `git revert`.

**Tech Stack:** Python 3.12, Django 6.1.2, Django Ninja 1.7.3, SQLite/PostgreSQL, scikit-learn, LightGBM, XGBoost, MAPIE, NumPy, Polars/Pandas, Stripe SDK (optional sandbox fallback), Sentry SDK (optional), GitHub Actions, GitHub Models API (`models: read`), CodeRabbit GitHub App, Playwright (CI only).

**Spec:** `D:\graduation\Atlas\docs\superpowers\specs\2026-12-12-autonomous-self-evolving-atlas-design.md`

## Global Constraints

- Strict **zero-emoji policy** across all templates, JS, Python prose, API responses, and outbound emails.
- Full **English + Arabic (`dir="rtl"`)** parity and responsive mobile layout down to `375px`.
- **NFR-01 / NFR-02:** All forecasts expressed as ranges (never false single-point certainty) and zero LLM-invented numbers.
- **3.8 GB Azure VM Memory Discipline:** Never import `torch` or `sentence-transformers` inside Gunicorn request paths; `living_rag.py` uses BM25 + numpy cosine over stored 384-d JSON vectors (~15 MB RAM).
- **Graceful No-Secrets Fallback:** 100% of unit tests (`python manage.py test apps`) MUST pass offline with zero external API keys (`STRIPE_SECRET_KEY`, `SENTRY_DSN`, `GITHUB_DISPATCH_TOKEN`, `ATLAS_AUTOMATION_SECRET`, `GEMINI_API_KEY`).
- **Hard CI Denylist (`safety_policy.py`):** Autonomous PRs may NEVER edit `apps/platform_core/auth.py`, `apps/api/routers_auth.py`, `atlas/settings.py`, `apps/platform_core/billing.py`, `src/early_warning/crisis_labels.py`, `src/agents/safety_policy.py`, `.github/workflows/*`, `.env*`, or any `*/migrations/*` file.
- **PowerShell 5.1 Locally:** Use `;` and `$LASTEXITCODE` (never `&&`/`||`).

## Review Focus

1. **Forged / Unconfigured Internal HMAC Webhooks:** Any request to `/api/internal/*` with missing/invalid `X-Atlas-Signature` OR when `ATLAS_AUTOMATION_SECRET` is empty must fail closed with HTTP `401`/`403` (pinned in Task 3).
2. **Untrusted Bug Report Prompt-Injection & Static XSS Guard:** Anonymous/guest `BugReport`s must never auto-dispatch into `AutonomousRelease`, and `safety_policy.py` must reject diffs containing `<script src=...>`, `eval(`, emojis, or `*/migrations/*` (pinned in Tasks 3 & 11).
3. **Missing / Zero Actuals in News-vs-Reality Verification:** `truth_auditor.py` must skip unresolved actuals cleanly without `ZeroDivisionError`, and clamp calibrated `NewsSourceConfig.empirical_trust_weight` strictly within `[0.3, 1.8]` (pinned in Task 7).
4. **Champion-vs-Challenger Regression Rejection:** Regressing challenger (`challenger_mae > champion_mae + 0.05` or `coverage < 0.85`) must be rejected with `verdict="rejected"`, leaving champion files untouched (pinned in Task 8).
5. **Idempotent / Double-Click Release Revert:** Calling `POST /api/admin/releases/{release_id}/revert` twice must return HTTP `400` cleanly without re-mutating DB/files or dispatching duplicate GitHub revert workflows (pinned in Task 3).

---

## File Structure Map

| Phase | Files Created (`[NEW]`) / Modified (`[MODIFY]`) | Responsibility |
|---|---|---|
| **Phase 1** | `[MODIFY] apps/platform_core/models.py`, `[NEW] apps/platform_core/migrations/0008_autonomous_platform_core.py`, `[MODIFY] apps/platform_core/admin.py` | Add `AutonomousRelease`, `FeatureFlag`, `RAGKnowledgeDocument`, `ForecastPredictionLog`, `ResearchExperiment`, `SubscriptionPlan`, `UserSubscription`; add `empirical_trust_weight` on `NewsSourceConfig` |
| **Phase 1** | `[NEW] apps/platform_core/middleware.py`, `[MODIFY] atlas/settings.py` | `AtlasErrorCaptureMiddleware` (dedup 500 capture), optional `sentry-sdk` init, automation/Stripe/GitHub env settings |
| **Phase 1** | `[NEW] src/agents/release_manager.py`, `[MODIFY] src/agents/coordinator.py`, `[MODIFY] src/agents/subagents.py` | Zero-Advisory auto-actions (`enrich_rag_corridor_profile`, `auto_verify_track_record`, `queue_autonomous_engineering_task`), HMAC webhook auth, GitHub `repository_dispatch`, priority queue drainer, unified revert |
| **Phase 1** | `[MODIFY] apps/api/routers_admin_lab.py`, `[MODIFY] apps/web/templates/web/admin_panel.html` | Release/Flag/Internal callback endpoints, trusted Bug auto-dispatch + Admin 1-click Dispatch AI Fix, unified 2-tab Admin Mission Control (no `Pending Advisory`) |
| **Phase 2** | `[NEW] src/llm/living_rag.py`, `[MODIFY] src/llm/atlas_rag.py` | Memory-safe BM25 + 384-d cosine Living Hybrid RAG indexer & retriever across all 222 countries, dossiers, news, track record lessons & citizen reports |
| **Phase 2** | `[MODIFY] apps/realtime/services/market_ingest.py`, `[NEW] src/forecasting/__init__.py`, `[NEW] src/forecasting/multi_horizon.py` | Add `HG=F` Copper & `^GSPC` proxies; Hourly/Daily/Monthly & MIDAS Real-Time GDP Proxy forecaster logging to `ForecastPredictionLog` |
| **Phase 2** | `[NEW] src/forecasting/truth_auditor.py`, `[MODIFY] apps/api/routers_admin_lab.py`, `[MODIFY] apps/web/templates/web/trust.html`, `[MODIFY] apps/web/templates/web/analytics.html` | News-vs-Reality & Prediction-vs-Actual verifier, bounded `NewsSourceConfig` weight calibration, live Multi-Horizon & Real-Time GDP cards on `/trust/` & `/analytics/` |
| **Phase 2** | `[NEW] src/mlops/__init__.py`, `[NEW] src/mlops/retrain_gate.py`, `[NEW] src/forecasting/quant_researcher.py`, `[MODIFY] apps/realtime/management/commands/run_atlas_mlops.py` | Training snapshot builder (`macro_panel_latest.parquet`, `atlas_qa_distill_latest.jsonl`), Champion-Challenger gate + checkpoint rollback, arXiv/OpenAlex Quant Research Scientist |
| **Phase 3** | `[NEW] apps/platform_core/billing.py`, `[NEW] apps/api/routers_billing.py`, `[MODIFY] apps/api/ninja.py`, `[MODIFY] apps/platform_core/management/commands/seed_atlas_v2_demo.py` | 4 subscription plans (including `Organization`-linked `university_campus`), Stripe Checkout/Webhook + sandbox fallback, off-by-default `enforce_subscription_paywalls` entitlement check |
| **Phase 3** | `[NEW] apps/web/templates/web/pricing.html`, `[MODIFY] apps/web/views.py`, `[MODIFY] apps/web/urls.py`, `[MODIFY] apps/web/templates/web/landing.html`, `[MODIFY] apps/web/templates/web/base_app.html`, `[MODIFY] apps/web/templates/web/admin_panel.html` | Public `/pricing/` editorial page, sidebar/landing links, Admin MRR + Feature Flags toggle panel |
| **Phase 4** | `[NEW] src/agents/safety_policy.py`, `[NEW] src/agents/skills/atlas_gui_skill.md`, `[NEW] src/agents/skills/atlas_dev_skill.md`, `[NEW] src/agents/competitor_scout.py`, `[NEW] src/agents/autonomous_engineer.py` | Hard CI file/migration/XSS/emoji policy validator, versioned GUI & Dev skills, Competitor GUI Scout, Reproduce-First Cloud Engineer + GitHub Models/Gemini client + CodeRabbit repair loop |
| **Phase 4** | `[NEW] .coderabbit.yaml`, `[NEW] .github/workflows/autonomous-engineer.yml`, `[NEW] .github/workflows/revert-release.yml`, `[NEW] .github/workflows/ml-retrain.yml`, `[NEW] .github/workflows/quant-research.yml`, `[NEW] scripts/smoke_check_live.py`, `[MODIFY] .github/workflows/deploy-azure-vm.yml`, `[MODIFY] scripts/update_atlas.sh` | Complete GitHub Actions Cloud Factory, fail-closed CodeRabbit gate, Playwright CI visual check, post-deploy live smoke check + auto `git revert`, VM Git hygiene |

---

## Phase 1 — Zero-Advisory Control Plane, Unified Ledger & Error Sentinel

### Task 1: Core Autonomous Platform Models & Single Consolidated Migration

**Files:**
- Modify: `apps/platform_core/models.py` (append models + add `empirical_trust_weight` on `NewsSourceConfig`)
- Create: `apps/platform_core/migrations/0008_autonomous_platform_core.py`
- Modify: `apps/platform_core/admin.py`
- Test: `apps/platform_core/tests_autonomous.py` (new dedicated test module to keep `tests.py` focused)

**Interfaces:**
- Produces:
  - `NewsSourceConfig.empirical_trust_weight` (`FloatField(default=1.0)`)
  - `FeatureFlag(key, name, description, is_enabled, rollout_tier, created_by_agent, updated_at)` + `FeatureFlag.is_active(key: str, default: bool = False) -> bool`
  - `AutonomousRelease(release_id, category, priority, source_bug, title, summary, git_branch, pr_number, pr_url, commit_sha, revert_commit_sha, coderabbit_status, coderabbit_summary, tests_passed, playwright_passed, smoke_check_passed, screenshot_before_url, screenshot_after_url, feature_flag_key, status, rollback_snapshot, deployed_at, reverted_at, reverted_by, created_at)` + `AutonomousRelease.generate_next_id() -> str` (`REL-0001`)
  - `RAGKnowledgeDocument(doc_key, doc_type, country_iso3, title, content_en, content_ar, metadata_json, embedding_384d, embedding_source, source_updated_at, indexed_at)`
  - `ForecastPredictionLog(horizon, country_iso3, target_metric, predicted_low, predicted_mid, predicted_high, actual_value, predicted_at, target_due_at, verified_at, within_band, direction_correct, abs_error, triggering_news_ids, news_signal_direction, news_matched_reality, model_version)`
  - `ResearchExperiment(experiment_id, paper_title, paper_url, source_db, hypothesis, horizon, challenger_algorithm, champion_mae, challenger_mae, champion_hit_rate, challenger_hit_rate, band_coverage_pct, verdict, pr_url, metrics_json, created_at)` + `ResearchExperiment.generate_next_id() -> str` (`EXP-0001`)
  - `SubscriptionPlan(slug, name_en, name_ar, price_usd_monthly, price_egp_monthly, billing_scope, stripe_price_id, ask_ai_daily_limit, features_json, is_active, sort_order)`
  - `UserSubscription(user, organization, plan, status, stripe_customer_id, stripe_subscription_id, current_period_end, created_at, updated_at)`

- [ ] **Step 1: Write failing model & ID-generation tests in `apps/platform_core/tests_autonomous.py`**
  - Assert `AutonomousRelease.generate_next_id()` returns `"REL-0001"`, `ResearchExperiment.generate_next_id()` returns `"EXP-0001"`, `FeatureFlag.is_active("enforce_subscription_paywalls", default=False)` returns `False` when absent and tracks DB toggles, and `UserSubscription` supports both `user`-scoped (`pro_household`) and `organization`-scoped (`university_campus`) rows.
- [ ] **Step 2: Run test to verify failure**
  - Run: `& "D:\graduation\Atlas\.venv\Scripts\python.exe" manage.py test apps.platform_core.tests_autonomous -v 2`
  - Expected: `ImportError` on new models.
- [ ] **Step 3: Implement all 7 models + `NewsSourceConfig.empirical_trust_weight` in `apps/platform_core/models.py` and register in `apps/platform_core/admin.py`**
- [ ] **Step 4: Generate and apply consolidated migration `0008_autonomous_platform_core`**
  - Run: `& "D:\graduation\Atlas\.venv\Scripts\python.exe" manage.py makemigrations platform_core --name autonomous_platform_core; & "D:\graduation\Atlas\.venv\Scripts\python.exe" manage.py migrate`
- [ ] **Step 5: Run tests to verify PASS & commit**
  - Run: `& "D:\graduation\Atlas\.venv\Scripts\python.exe" manage.py test apps.platform_core.tests_autonomous -v 2`
  - Commit: `feat(models): add autonomous release, feature flag, RAG, forecast ledger, research, and subscription models`

---

### Task 2: Runtime 500 Error Capture Middleware & Settings Plumbing

**Files:**
- Create: `apps/platform_core/middleware.py`
- Modify: `atlas/settings.py` (register `AtlasErrorCaptureMiddleware`, optional `sentry-sdk` init when `SENTRY_DSN` set, add `ATLAS_AUTOMATION_SECRET`, `GITHUB_REPO`, `GITHUB_DISPATCH_TOKEN`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `ATLAS_MAX_AUTO_BUGFIX_PER_DAY=2`, `ATLAS_MAX_AUTO_GUI_PER_3DAYS=1`)
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Produces:
  - `AtlasErrorCaptureMiddleware.process_exception(request, exception) -> None`: deduplicates unhandled server exceptions by `(page_path, exception.__class__.__name__)` within 24h into `BugReport(reporter_username="System-Sentinel", severity="critical")` and calls `enqueue_bug_autofix(bug)` safely without masking the original exception.

- [ ] **Step 1: Write failing test `test_error_capture_middleware_deduplicates_500_into_bug_and_release`**
  - Invoke `AtlasErrorCaptureMiddleware.process_exception` twice on `/analytics/` with `ValueError("boom")` → assert exactly 1 `BugReport` (`reporter_username="System-Sentinel"`, `severity="critical"`, `page_path="/analytics/"`) and 1 queued `AutonomousRelease(category="bug_fix", priority=1)`.
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Implement `AtlasErrorCaptureMiddleware` in `apps/platform_core/middleware.py` and add settings + optional `sentry_sdk.init(...)` guard in `atlas/settings.py`**
- [ ] **Step 4: Run tests to verify PASS & commit**

---

### Task 3: Zero-Advisory Release Manager, HMAC Auth, Trusted Bug Dispatch & Unified Revert

**Files:**
- Create: `src/agents/release_manager.py`
- Modify: `src/agents/coordinator.py` (add `enrich_rag_corridor_profile`, `auto_verify_track_record`, `queue_autonomous_engineering_task` to `AUTO_EXECUTABLE_ACTIONS` + execute/revert handlers)
- Modify: `src/agents/subagents.py` (convert `CoverageGap-Scout`, `Freshness-Auditor`, and `UserPulse-Analyst` drop-off findings from `advisory_feature` to the new auto-executable action types)
- Modify: `apps/api/routers_admin_lab.py` (auto-dispatch verified non-guest bugs in `POST /api/bugs/report`, add Admin 1-click `POST /api/admin/bugs/{bug_id}/dispatch-fix`, `GET /api/admin/releases`, `POST /api/admin/releases/{release_id}/revert`, `GET /api/admin/feature-flags`, `PATCH /api/admin/feature-flags/{key}`, `POST /api/internal/releases/callback`, `GET /api/internal/behavior-summary`, `GET /api/internal/warehouse/export-delta`)
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Consumes: `AutonomousRelease`, `FeatureFlag`, `BugReport`, `RAGKnowledgeDocument`, `TrackRecordEntry` (Task 1)
- Produces:
  - `verify_internal_hmac(request) -> None` (raises `HttpError(403)` if `ATLAS_AUTOMATION_SECRET` unset or `hmac.compare_digest` fails on `X-Atlas-Signature`)
  - `enqueue_bug_autofix(bug: BugReport, force_admin: bool = False) -> Optional[AutonomousRelease]` (auto-dispatches ONLY `System-Sentinel` 500s, verified non-guest users, or `force_admin=True`; respects `ATLAS_MAX_AUTO_BUGFIX_PER_DAY` leaving overflow `status="queued"`)
  - `dispatch_github_workflow(event_type: str, client_payload: dict) -> bool` (calls GitHub `repository_dispatch` when `GITHUB_DISPATCH_TOKEN` configured; clean no-op `False` offline/in tests)
  - `drain_queued_releases() -> int` (dispatches highest-priority queued releases within daily caps)
  - `revert_autonomous_release(release: AutonomousRelease, admin_user=None) -> str` (idempotent guard raising `ValueError` if already `reverted`/`auto_reverted`; disables linked `FeatureFlag`; restores local snapshot OR dispatches `atlas-revert-release`)

- [ ] **Step 1: Write failing tests covering Review Focus #1, #2, #5 + Zero-Advisory actions**
  - `test_internal_hmac_fails_closed_when_unconfigured_or_forged`: assert `POST /api/internal/releases/callback` returns `403` with missing/wrong signature or blank secret, and `200` with valid HMAC-SHA256 updating `AutonomousRelease` + marking `BugReport` `solved`.
  - `test_trusted_bug_dispatch_blocks_anonymous_and_guest_auto_dispatch`: submit bug as anonymous and as 60s guest (including prompt-injection text) → assert `AutonomousRelease.objects.filter(source_bug=...).count() == 0`; submit as verified non-guest Citizen → assert `AutonomousRelease(status="queued")` created; Admin `POST /api/admin/bugs/{id}/dispatch-fix` dispatches guest bug cleanly.
  - `test_zero_advisory_auto_actions_and_idempotent_double_revert`: execute `enrich_rag_corridor_profile` and `auto_verify_track_record` with snapshots → revert once (`200`), revert second time (`400`, no duplicate dispatch).
- [ ] **Step 2: Run tests to verify failure**
- [ ] **Step 3: Implement `src/agents/release_manager.py`, update `coordinator.py`, `subagents.py`, and `routers_admin_lab.py`**
- [ ] **Step 4: Run full `apps.platform_core` tests (verify existing `test_v5_...` still passes!) & commit**

---

### Task 4: Unified 2-Tab Admin Mission Control UI (Remove `Pending Advisory`, Add Releases + Feature Flags + Bug Dispatch)

**Files:**
- Modify: `apps/web/templates/web/admin_panel.html`
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Consumes: `GET /api/admin/agents/status`, `GET /api/admin/releases`, `POST /api/admin/releases/{id}/revert`, `GET /api/admin/feature-flags`, `PATCH /api/admin/feature-flags/{key}`, `POST /api/admin/bugs/{id}/dispatch-fix` (Task 3)

- [ ] **Step 1: Write failing UI template test `test_admin_panel_has_zero_advisory_tabs_and_feature_flags`**
  - Fetch `/admin-panel/` authenticated as Admin → assert `"Pending Advisory"` is NOT present, `"Auto-Shipped & Revertible"` IS present, `"Reverted & Audit History"` IS present, `"adm-flags-list"` IS present, `"adm-research-section"` IS present, and zero emojis appear in `admin_panel.html`.
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Update `apps/web/templates/web/admin_panel.html`**
  - Replace 3 proposal tabs with 2 unified tabs merging `AdminAgentProposal` + `AutonomousRelease` (showing PR links, CodeRabbit status badges, Feature Flag inline switches, and 1-click **Revert Fix** / **Revert Release** buttons).
  - Add **Dispatch AI Fix** button on open guest/anonymous rows in Reported Bugs panel.
  - Add **Live Feature Flags Kill-Switch** card.
- [ ] **Step 4: Run tests to verify PASS & commit**

---

## Phase 2 — Living Hybrid RAG, Multi-Horizon Real-Time GDP, News-vs-Reality Auditor & Quant Research Scientist

### Task 5: Memory-Safe Living Hybrid RAG Store Wired into `atlas_rag.py`

**Files:**
- Create: `src/llm/living_rag.py`
- Modify: `src/llm/atlas_rag.py` (merge `search_living_rag(...)` into `retrieve_rag_context(...)` while preserving `assess_headline_link_to_country()` deterministic causal filter)
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Consumes: `RAGKnowledgeDocument` (Task 1), `Country`, `MacroObservation`, `NewsHeadline`, `TrackRecordEntry`, `CitizenGroundReport`, `load_chronic_dossiers()`
- Produces:
  - `compute_lightweight_384d(text: str) -> List[float]` (pure-NumPy deterministic 384-d vector, zero PyTorch import!)
  - `reindex_living_rag(country_isos: Optional[List[str]] = None, limit_news: int = 120) -> Dict[str, int]` (upserts `country_dossier`, `corridor_profile`, `macro_release`, `track_record_lesson`, `news_digest`, `citizen_pulse` into `RAGKnowledgeDocument`)
  - `search_living_rag(query_text: str, country_iso3: Optional[str] = None, top_k: int = 5) -> List[Dict[str, Any]]` (`score = 0.65 * cosine + 0.35 * normalized_bm25`)

- [ ] **Step 1: Write failing test `test_living_rag_index_hybrid_search_and_atlas_rag_integration`**
  - Call `reindex_living_rag(country_isos=["EGY", "TUR"])` → assert `RAGKnowledgeDocument.objects.count() >= 4`, `search_living_rag("Egypt inflation cooking oil reserves", country_iso3="EGY")` returns ranked hits with `score > 0`, and `retrieve_rag_context("Egypt inflation", user_iso3="EGY")` includes `"Living Hybrid RAG"` in `sources_used` without importing `torch`.
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Implement `src/llm/living_rag.py` and wire cleanly into `src/llm/atlas_rag.py`**
- [ ] **Step 4: Run full `apps` tests (verify existing `ask-atlas` & RAG tests pass!) & commit**

---

### Task 6: Multi-Horizon Forecaster (Hourly / Daily / Monthly + MIDAS Real-Time GDP Proxy)

**Files:**
- Modify: `apps/realtime/services/market_ingest.py` (add `HG=F` Industrial Copper & `^GSPC` S&P 500 to `TICKERS` + `HISTORICAL_WAYPOINTS`)
- Create: `src/forecasting/__init__.py`
- Create: `src/forecasting/multi_horizon.py`
- Modify: `apps/api/routers_macro.py` (add `GET /api/forecast/multi-horizon/{country_iso3}` returning hourly/daily/monthly + MIDAS Real-Time GDP Proxy nowcast with 90% bands & proxy breakdown)
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Consumes: `CommodityLivePrice`, `NewsHeadline`, `MacroObservation`, `ForecastPredictionLog` (Task 1), `load_chronic_dossiers()`
- Produces:
  - `compute_midas_realtime_gdp(country_iso3: str, fetch_fred: bool = False) -> Dict[str, Any]` (fuses baseline IMF/WDI GDP + high-frequency Copper/Oil/FX/Equity momentum + 222-country News Economic Activity Index into `{realtime_gdp_mid, low_90, high_90, baseline_gdp, hf_adjustment_pp, proxies_used}`)
  - `generate_multi_horizon_forecasts(country_iso3: str = "EGY", persist: bool = True, fetch_fred: bool = False) -> Dict[str, Any]` (produces Hourly FX/Gold/Oil, Daily Risk/Basket, Monthly CPI + MIDAS Real-Time GDP, and Annual 2027/2028 forecasts; when `persist=True`, stamps deduplicated rows into `ForecastPredictionLog` linking triggering `NewsHeadline` IDs & signal direction)

- [ ] **Step 1: Write failing test `test_multi_horizon_and_midas_realtime_gdp_forecast_persistence`**
  - Call `generate_multi_horizon_forecasts("EGY", persist=True, fetch_fred=False)` → assert all 4 horizons returned (`hourly`, `daily`, `monthly`, `annual`), every forecast satisfies `low <= mid <= high` (NFR-01), `ForecastPredictionLog.objects.count() >= 4`, and `GET /api/forecast/multi-horizon/EGY` returns HTTP `200` with `midas_realtime_gdp`.
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Add `HG=F` & `^GSPC` to `market_ingest.py`, implement `src/forecasting/multi_horizon.py`, and add endpoint in `routers_macro.py`**
- [ ] **Step 4: Run tests to verify PASS & commit**

---

### Task 7: Closed-Loop News-vs-Reality Truth Auditor & Live Track Record / Analytics Scorecards

**Files:**
- Create: `src/forecasting/truth_auditor.py`
- Modify: `apps/api/routers_admin_lab.py` (enrich `GET /api/trust/track-record` with `multi_horizon_accuracy` & `news_vs_reality` scorecards + `source_credibility_leaderboard`)
- Modify: `apps/web/templates/web/trust.html` (add **Hourly / Daily / Monthly / Real-Time GDP Accuracy & News-vs-Reality Verification** section, bilingual EN/AR, zero emojis)
- Modify: `apps/web/templates/web/analytics.html` (add **Real-Time GDP Nowcast (MIDAS) & Multi-Horizon Outlook** card)
- Modify: `apps/realtime/management/commands/run_atlas_mlops.py` (hook `generate_multi_horizon_forecasts()`, `audit_matured_predictions()`, and `reindex_living_rag()` into `realtime` & `daily` modes)
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Consumes: `ForecastPredictionLog`, `CommodityLivePrice`, `MacroObservation`, `NewsHeadline`, `NewsSourceConfig`, `RAGKnowledgeDocument`
- Produces:
  - `audit_matured_predictions(now=None) -> Dict[str, Any]` (resolves all due unverified `ForecastPredictionLog` rows against real observed prices/macro actuals; computes `within_band`, `direction_correct`, `abs_error`, `news_matched_reality`; calibrates `NewsSourceConfig.empirical_trust_weight` clamped strictly to `[0.3, 1.8]` with rollback snapshot; writes verified miss lessons into `RAGKnowledgeDocument`)
  - `get_truth_accuracy_summary() -> Dict[str, Any]` (per-horizon hit rate, band coverage, MAE, News-vs-Reality match rate, top & bottom news source accuracy)

- [ ] **Step 1: Write failing test covering Review Focus #3 + News-vs-Reality verification**
  - Seed 3 matured `ForecastPredictionLog` rows (1 gold forecast hitting inside band with matching bullish news, 1 FX forecast missing with false-alarm news from `"RumorWire"`, 1 target with no observed actual yet).
  - Run `audit_matured_predictions()` → assert zero crash on missing actual (stays `verified_at=None`), 2 rows verified (`within_band` & `news_matched_reality` exact), `"RumorWire"` `empirical_trust_weight` decreased and stays within `[0.3, 1.8]`, and `GET /api/trust/track-record` includes `multi_horizon_accuracy` & `news_vs_reality`.
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Implement `src/forecasting/truth_auditor.py`, wire into `routers_admin_lab.py`, `run_atlas_mlops.py`, `trust.html`, and `analytics.html`**
- [ ] **Step 4: Run tests to verify PASS & commit**

---

### Task 8: Training Dataset Curator, Champion-vs-Challenger ML Gate & Quant Research Scientist (arXiv/OpenAlex)

**Files:**
- Create: `src/mlops/__init__.py`
- Create: `src/mlops/retrain_gate.py`
- Create: `src/forecasting/quant_researcher.py`
- Modify: `apps/api/routers_admin_lab.py` (add `GET /api/admin/research-experiments` + `POST /api/admin/research/run`)
- Modify: `apps/web/templates/web/admin_panel.html` (render **Quant Research & Champion-Challenger Leaderboard** in `#adm-research-section`)
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Consumes: `MacroObservation`, `ForecastPredictionLog`, `TrackRecordEntry`, `ResearchExperiment`, `AutonomousRelease`
- Produces:
  - `build_training_snapshots(out_dir: Path) -> Dict[str, Any]` (exports `macro_panel_latest.parquet` / CSV + `atlas_qa_distill_latest.jsonl`)
  - `evaluate_champion_challenger(champion_metrics: dict, challenger_metrics: dict, task: str) -> Tuple[bool, str]` (strict non-regression rule: Nowcasting `challenger_mae <= champion_mae + 0.05` & `coverage >= 0.85`; Early Warning `challenger_roc_auc >= champion_roc_auc - 0.005`)
  - `backup_and_promote_artifacts(artifact_paths: List[Path], checkpoint_root: Path, approved: bool) -> Dict[str, Any]` + `restore_ml_checkpoint(checkpoint_dir: Path, target_dir: Path) -> int`
  - `search_forecasting_literature(queries: Optional[List[str]] = None, fetch_remote: bool = True) -> List[Dict[str, Any]]` (queries free arXiv Atom API + OpenAlex API with clean offline fallback)
  - `run_quant_research_tournament(horizon: str = "monthly", fetch_remote: bool = False) -> ResearchExperiment` (runs walk-forward purged backtest comparing Champion Ridge vs. Challenger MIDAS-ElasticNet / Huber / News-Augmented GBDT, saves `ResearchExperiment`, promotes ONLY on strict improvement)

- [ ] **Step 1: Write failing test covering Review Focus #4 + checkpoint rollback + literature parser**
  - Test `evaluate_champion_challenger` rejects worse MAE (`3.5` vs `2.1`) and low coverage (`0.72`) and promotes improved challenger (`1.8` vs `2.1`, coverage `0.91`).
  - Test `backup_and_promote_artifacts` + `restore_ml_checkpoint` inside `tempfile.TemporaryDirectory()` restores exact prior bytes.
  - Test `run_quant_research_tournament(fetch_remote=False)` creates a valid `ResearchExperiment` (`EXP-0001`) with `champion_mae`, `challenger_mae`, and `verdict in ("promoted", "rejected")`, and `GET /api/admin/research-experiments` returns HTTP `200` for Admin (`403` for Citizen).
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Implement `src/mlops/retrain_gate.py`, `src/forecasting/quant_researcher.py`, Admin endpoints, and Admin Research Leaderboard card**
- [ ] **Step 4: Run tests to verify PASS & commit**

---

## Phase 3 — Graduation-Safe Subscription & Revenue Foundation

### Task 9: Subscription Plans, Stripe Checkout/Webhook & Off-by-Default Paywall Entitlements

**Files:**
- Create: `apps/platform_core/billing.py`
- Create: `apps/api/routers_billing.py`
- Modify: `apps/api/ninja.py` (mount `billing_router` at `/billing`)
- Modify: `apps/platform_core/management/commands/seed_atlas_v2_demo.py` (seed 4 `SubscriptionPlan`s + default `FeatureFlag(key="enforce_subscription_paywalls", is_enabled=False)`)
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Consumes: `SubscriptionPlan`, `UserSubscription`, `FeatureFlag`, `Organization`, `OrganizationMembership` (Task 1)
- Produces:
  - `seed_default_plans_and_flags() -> None` (idempotently seeds `free_citizen`, `pro_household`, `institutional_analyst`, `university_campus` + `enforce_subscription_paywalls=False`)
  - `get_effective_subscription(user) -> Dict[str, Any]` (checks user's active `UserSubscription` AND inherited `Organization`-level `university_campus` subscription!)
  - `check_entitlement(user, feature_key: str) -> Tuple[bool, str]` (always `(True, "paywall_disabled")` when `enforce_subscription_paywalls=False` OR user is `admin`/`*_demo`; enforces tier rules cleanly when toggled `True`)
  - Endpoints: `GET /api/billing/plans` (public), `GET /api/billing/my-subscription` (auth), `POST /api/billing/checkout` (real Stripe Checkout when `STRIPE_SECRET_KEY` set, clean sandbox upgrade preview otherwise), `POST /api/billing/webhook` (HMAC Stripe signature verification), `GET /api/admin/billing/mrr` (Admin-only MRR & subscriber counts)

- [ ] **Step 1: Write failing tests for plans, Org inheritance, sandbox checkout & off-by-default paywall flag**
  - Verify `seed_default_plans_and_flags()` seeds 4 plans and `enforce_subscription_paywalls=False`.
  - Verify `check_entitlement(free_citizen, "unlimited_ai")` returns `True` while flag is `False`, returns `False` when flag flipped to `True`, and returns `True` for a student inside an `Organization` holding an active `university_campus` `UserSubscription`!
  - Verify `GET /api/billing/plans` is public (`200`), `POST /api/billing/checkout` activates sandbox preview cleanly without Stripe key, and `GET /api/admin/billing/mrr` returns MRR for Admin (`403` for Citizen).
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Implement `billing.py`, `routers_billing.py`, mount in `ninja.py`, and wire seeding in `seed_atlas_v2_demo.py`**
- [ ] **Step 4: Run full `apps` tests (verify zero regression on existing tests!) & commit**

---

### Task 10: Public `/pricing/` Editorial Page & Admin MRR Dashboard Section

**Files:**
- Create: `apps/web/templates/web/pricing.html`
- Modify: `apps/web/views.py` (add public `pricing_view` — intentionally NOT wrapped with `@require_web_session`)
- Modify: `apps/web/urls.py` (add `path("pricing/", views.pricing_view, name="atlas_pricing")`)
- Modify: `apps/web/templates/web/landing.html` (add `Pricing` link in top nav)
- Modify: `apps/web/templates/web/base_app.html` (add `Plans & Pricing` link in sidebar)
- Modify: `apps/web/templates/web/admin_panel.html` (add **Revenue & Subscriptions (MRR)** KPI/summary card)
- Test: `apps/platform_core/tests_autonomous.py`

- [ ] **Step 1: Write failing test `test_public_pricing_page_accessible_without_login_and_zero_emojis`**
  - Unauthenticated `Client().get("/pricing/")` returns `200`, contains all 4 plan tiers, has zero emojis, while `Client().get("/app/")` STILL redirects `302` to `/?auth_required=1`.
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Create `pricing.html` (editorial design matching `studio.css`, bilingual EN/AR, responsive) and wire `views.py`, `urls.py`, `landing.html`, `base_app.html`, and Admin MRR card in `admin_panel.html`**
- [ ] **Step 4: Run tests to verify PASS & commit**

---

## Phase 4 — GitHub Actions Cloud Engineer Factory, Competitor GUI Designer & CodeRabbit Gate

### Task 11: Deterministic Hard Safety Policy, Versioned GUI/Dev Skills, Competitor Scout & Reproduce-First Autonomous Engineer

**Files:**
- Create: `src/agents/safety_policy.py`
- Create: `src/agents/skills/atlas_gui_skill.md`
- Create: `src/agents/skills/atlas_dev_skill.md`
- Create: `src/agents/competitor_scout.py`
- Create: `src/agents/autonomous_engineer.py`
- Test: `apps/platform_core/tests_autonomous.py`

**Interfaces:**
- Produces:
  - `validate_changed_files_and_diff(changed_paths: List[str], diff_text: str) -> Tuple[bool, List[str]]` (enforces denylist including `*/migrations/*`, max 12 files, max 800 added lines, zero emojis in templates/JS/UI strings, zero `<script src="http...">`/`eval(`/unsafe script injection)
  - `run_competitor_benchmark(fetch_remote: bool = False) -> Dict[str, Any]` (benchmarks public open macro/gold/market sites + ATLAS Markov drop-offs into concrete verified-data UI improvement proposals)
  - `call_cloud_coding_llm(system_prompt: str, user_prompt: str) -> str` (GitHub Models API primary using `GITHUB_TOKEN`, free Google AI Studio Gemini API fallback using `GEMINI_API_KEY`)
  - `run_autonomous_engineer_cli(mode: str, payload_json: str)` (supports `--mode bugfix`, `--mode competitor-gui`, `--mode growth`, `--mode repair-coderabbit`; bugfix enforces Phase A failing reproduction test before Phase B patching; validates `safety_policy.py` before committing)

- [ ] **Step 1: Write failing tests covering Review Focus #2 + policy denylist + competitor scout**
  - Assert `validate_changed_files_and_diff` blocks edits to `apps/platform_core/auth.py`, `apps/platform_core/billing.py`, `apps/platform_core/migrations/0009_auto.py`, `.github/workflows/deploy-azure-vm.yml`, diffs with emojis, diffs with `<script src="https://evil.test/x.js">`, and diffs > 12 files; and passes clean template/JS/view/test diffs!
  - Assert `run_competitor_benchmark(fetch_remote=False)` returns structured benchmark proposals grounded in ATLAS's existing APIs.
  - Assert `skills/atlas_gui_skill.md` and `skills/atlas_dev_skill.md` exist and contain zero emojis.
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Implement `safety_policy.py`, both skill files, `competitor_scout.py`, and `autonomous_engineer.py`**
- [ ] **Step 4: Run tests to verify PASS & commit**

---

### Task 12: CodeRabbit Config, GitHub Actions Cloud Factory Workflows, Live Smoke Sentinel & VM Git Hygiene

**Files:**
- Create: `.coderabbit.yaml`
- Create: `scripts/smoke_check_live.py`
- Create: `.github/workflows/autonomous-engineer.yml` (handles `atlas-auto-bugfix`, `atlas-competitor-gui`, `atlas-growth-upgrade` + 3-day schedule; runs `autonomous_engineer.py` → `safety_policy.py` → `manage.py test apps` → headless Playwright 375px/RTL/screenshot check → opens PR → polls fail-closed CodeRabbit review with max 2 repair loops → auto-merges → calls HMAC callback)
- Create: `.github/workflows/revert-release.yml` (handles `atlas-revert-release` dispatch → `git revert --no-edit <commit_sha>` → pushes `main` → triggers deploy + HMAC callback)
- Create: `.github/workflows/ml-retrain.yml` (weekly + dispatch: pulls HMAC warehouse delta → runs `retrain_gate.py` Champion-Challenger + neural `ATLAS-CrisisEmbed` RAG embedding refresh → opens PR on promotion)
- Create: `.github/workflows/quant-research.yml` (weekly + dispatch: runs `quant_researcher.py` arXiv/OpenAlex tournament → opens PR on strict Champion win)
- Modify: `.github/workflows/deploy-azure-vm.yml` (add post-deploy `scripts/smoke_check_live.py` step that automatically runs `git revert --no-edit HEAD && git push origin main` + redeploys if live smoke check fails!)
- Modify: `scripts/update_atlas.sh` (preserve/reconcile VM-mutated `results/early_warning/mlops_status.json` cleanly before `git pull --ff-only origin main` so deploys & reverts never fail on pull conflicts)
- Test: `apps/platform_core/tests_autonomous.py`

- [ ] **Step 1: Write failing tests validating `.coderabbit.yaml`, workflow YAML syntax, and `smoke_check_live.py` logic**
  - Parse `.coderabbit.yaml` and all 5 `.github/workflows/*.yml` files cleanly (valid YAML, `models: read` present where needed, `safety_policy.py` & fail-closed CodeRabbit step referenced).
  - Unit-test `scripts/smoke_check_live.py` against mocked HTTP responses (pass on healthy 200/302 responses; non-zero exit code when `/api/health` returns 500 or `/app/` leaks 200 unauthenticated).
- [ ] **Step 2: Run test to verify failure**
- [ ] **Step 3: Create `.coderabbit.yaml`, `scripts/smoke_check_live.py`, the 4 new GitHub Actions workflows, and update `deploy-azure-vm.yml` + `update_atlas.sh`**
- [ ] **Step 4: Run complete verification suite (`python manage.py check`, `python manage.py test apps --verbosity 2`, `collectstatic --noinput`) & commit**

---

## Verification Plan (Final Whole-Branch Sign-Off)

1. `python manage.py check` → 0 issues.
2. `python manage.py test apps --verbosity 2` → 100% pass across all 27 existing tests + all new autonomous/RAG/Multi-Horizon/Truth-Auditor/Quant-Research/Billing/Safety-Policy tests (zero modified production `results/early_warning/*.json` files on disk!).
3. `python manage.py collectstatic --noinput --clear` → clean build.
4. Fresh `code-reviewer` check on the full diff before pushing & deploying to `https://atlasecon.tech`.
5. Manual verification checklist on `https://atlasecon.tech`:
   - `/admin-panel/` shows **2 tabs** (zero `Pending Advisory`), Live Feature Flags, Reported Bugs with **Dispatch AI Fix**, Quant Research Leaderboard, and Subscription MRR.
   - `/trust/` shows live **Hourly / Daily / Monthly / Real-Time GDP Accuracy & News-vs-Reality Verification** scorecards.
   - `/pricing/` loads publicly without login while `/app/` & `/globe/` remain strictly gated (`302`).
   - One-time Student Pack secret checklist applied on GitHub (`spiderghoost/Atlas`) + Azure VM `.env` activates 24/7 Cloud PR Factory + CodeRabbit + Sentry + Stripe.
