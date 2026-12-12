# ATLAS Autonomous Self-Evolving Platform — Design Specification

**Date:** 2026-12-12  
**Project:** ATLAS Economic Intelligence (`D:\graduation\Atlas` / `https://atlasecon.tech` / `spiderghoost/Atlas`)  
**Selected Architecture:** Approach B — Split-Brain Student-Pack Cloud Factory  
**Status:** Ready for User Approval (Builder Check Completed)

---

## 1. Intent & Why

ATLAS currently runs a 3-tier site coordinator (`ATLAS-Director`), a live Django 6 + Django Ninja platform on Azure (`atlasecon.tech`), 222-country forecasting/early-warning models, a 3D World Globe, behavioral data science telemetry, and a user `BugReport` intake flow. Today:

1. Non-trivial ideas still stop in a manual **Pending Advisory** tab waiting for human approval.
2. Submitted `BugReport`s log to the database and email support, but no autonomous engineer reproduces, patches, tests, reviews, and deploys fixes automatically.
3. No agent actively benchmarks competitor economic/market/fintech websites' GUIs and features to design and ship real UI or product upgrades.
4. No automated training-dataset curation, champion-vs-challenger ML retraining gate, or persistent multi-source Living Hybrid RAG store runs continuously.
5. No monetization/subscription foundation exists yet to grow ATLAS into a real commercial SaaS product.

**What success looks like:** Opening `atlasecon.tech` and `/admin-panel/` and seeing ATLAS operate like a real self-running startup—continuously updating its data warehouse, curating training datasets, retraining ML models safely, enriching its Living Hybrid RAG, automatically reproducing and fixing bugs, benchmarking competitor websites to ship polished UI/feature upgrades, and growing toward a subscription revenue model—with **zero `Pending Advisory` queue**, automated **CodeRabbit + test verification**, and a **1-click Revert** (plus instant feature-flag kill-switch) for every change after it ships.

---

## 2. Goals, Non-Goals & Anti-Goals (Red Lines)

### Goals
- **G1 — Zero-Advisory Post-Facto Control:** Eliminate the `Pending Advisory` UI tab completely. Actionable ops/data/RAG/ML/bug/GUI/growth work executes automatically through its guarded pipeline and appears in Admin Mission Control under **Auto-Shipped & Revertible** with full audit details and 1-click **Revert**.
- **G2 — Continuous Data, Training Datasets, Safe ML Retraining & Living Hybrid RAG:** Keep `MacroObservation` (World Bank WDI), IMF WEO, live commodities/gold/FX, 222-country news, and citizen reports fresh; curate clean training snapshots from accumulated data; run **Champion-vs-Challenger** ML retraining (promoting only if out-of-sample metrics hold or improve, with 1-click checkpoint rollback); and maintain a persistent **Living Hybrid RAG** store powering `Ask ATLAS AI`, `Explain Why`, and internal agents across all 222 countries.
- **G3 — Autonomous Bug-Fix Engineer:** Automatically triage server-captured 500/Sentry crashes and verified signed-in (non-guest) `BugReport`s, require a **failing regression test proving reproducibility first**, write a minimal fix, verify tests + CodeRabbit review, deploy live, and mark the bug `Auto-Fixed` (linking the exact Git commit SHA and Revert button). Anonymous/guest reports still log and email support with a 1-click **Dispatch AI Fix** button for Admin.
- **G4 — Competitor Scout & GUI/Feature Engineer:** Periodically inspect curated benchmark macro/fintech/gold-index websites, extract UI/UX and feature gaps alongside ATLAS's behavioral drop-off metrics, and ship responsive, bilingual (EN/AR), zero-emoji upgrades backed by verified ATLAS data and governed by versioned **ATLAS GUI Skill** and **ATLAS Dev Skill** specs.
- **G5 — Multi-Layer Code Review & Runtime Safety Gate:** Every AI-authored PR must pass: (a) deterministic CI file/security/zero-emoji policy check, (b) full Django test suite + headless Playwright DOM/RTL/375px sanity check with before/after screenshots, (c) **fail-closed CodeRabbit** PR review (fixing all `critical`/`major` findings before merge, max 2 repair passes), and (d) post-deploy live HTTP smoke check with automatic `git revert` on failure.
- **G6 — Subscription & Revenue Foundation:** Ship 4 tiers (`Free Citizen`, `Pro Household`, `Institutional Analyst`, and Organization-level `University Campus`), Stripe Checkout + Webhook plumbing (using Student Pack `$25` fee credit), a publicly accessible `/pricing/` page, and an Admin MRR & Feature-Flag dashboard—with hard paywall enforcement placed behind an **off-by-default `FeatureFlag`** (`enforce_subscription_paywalls = False`) and demo/admin accounts always exempt so graduation demos work cleanly now and commercial charging turns on in 1 click.
- **G7 — Autonomous Quant Research, Multi-Horizon Predictions (Hourly / Daily / Monthly / Real-Time GDP) & News-vs-Reality Verification:** Continuously research peer-reviewed forecasting algorithms (arXiv `q-fin.EC`/`econ.EM`/`stat.ML` + OpenAlex + IMF/Fed research), estimate **real-time GDP** beyond lagged annual WDI using mixed-frequency proxies (**MIDAS / Bridge Equations** combining FRED, IMF/World Bank, Copper/Oil/Gold/FX/equity proxies, and live 222-country news velocity), generate timestamped **Hourly, Daily, Monthly, and Annual** predictions with 90% conformal ranges, and automatically compare **News Claims & Predictions vs. Real Observed Results** once each horizon matures—feeding empirical errors back into model challenger tournaments and news-source credibility weights.

### Non-Goals
- **NG1:** Rewriting ATLAS from Django 6 / Django Ninja / vanilla JS into React/Next.js.
- **NG2:** Integrating 15+ redundant Student Pack tools. Only the 5 high-leverage pack tools are wired: **GitHub Pro + Actions + GitHub Models**, **CodeRabbit + CodeScene/Codecov**, **Sentry**, **Stripe**, and **built-in DB Feature Flags (with optional ConfigCat sync)**.
- **NG3:** Running PyTorch, `sentence-transformers`, LightGBM/XGBoost training, or Chromium browsers inside the 3.8 GB Azure VM. All heavy ML training, neural embedding batching, and Playwright checks offload to free 7 GB GitHub Actions runners.
- **NG4:** Unbounded self-modification loops. Daily PR budgets, diff limits, and CodeRabbit retry caps (max 2 repair loops) are hard-enforced.

### Anti-Goals (Hard Red Lines)
- **AG1 — Production Outage / VM OOM:** An AI-pushed change breaks `/`, `/app/`, `/globe/`, `/analytics/`, `/indexes/`, `/pricing/`, `/admin-panel/`, or `/api/health`, or pushes the 3.8 GB VM into OOM. Every deploy runs a live smoke check and auto-reverts within 90 seconds on failure.
- **AG2 — Unguarded Editing of Critical Security, Schema, Billing, or ML Files:** Deterministic CI policy (`src/agents/safety_policy.py`) blocks autonomous PRs from touching:
  - Auth, RBAC, session timeouts, tokens (`apps/platform_core/auth.py`, `apps/api/routers_auth.py`)
  - **All Django migrations** (`*/migrations/*`) — guaranteeing every autonomous Git release is 100% statelessly reversible via `git revert` with zero `django_migrations` drift
  - Secrets, settings, and billing/pricing verification (`atlas/settings.py`, `apps/platform_core/billing.py`, `.env*`)
  - Core ML crisis ground-truth labels and temporal evaluation splits (`src/early_warning/crisis_labels.py`, `TRAIN_END_YEAR`/`TEST_START_YEAR`)
  - CI safety workflows & policy itself (`.github/workflows/*`, `src/agents/safety_policy.py`)
  - Inline `<script src="http...">` external script injections, `eval()`, `document.write()`, or raw HTML injection patterns in templates/JS.
- **AG3 — Aesthetic & Policy Regression:** Any emoji in UI templates/JS/Python prose, broken Arabic RTL layout, hardcoded/invented financial numbers (NFR-02), or unauthenticated leaks on protected workspace routes (landing auth gate).

---

## 3. Environment & Constraints

| Constraint | Concrete Value / Reality |
|---|---|
| **Production VM** | Azure Ubuntu 24.04 LTS (`68.210.144.41`, `https://atlasecon.tech`), **2 vCPUs, 3.8 GB RAM**, Gunicorn (`--workers 2 --threads 4`), Caddy, SQLite (`data/atlas.sqlite3`), local `Qwen2.5-1.5B` GGUF, lightweight `requirements-hf.txt` (no `torch`/`lightgbm`/`xgboost`/`playwright`). |
| **Zero Credit Card / $0 Budget** | Powered by **GitHub Student Developer Pack**: GitHub Pro + Actions (3,000 min/mo, 7 GB RAM), **GitHub Models API** (`GITHUB_TOKEN` with `models: read`, plus optional free Google AI Studio Gemini fallback), CodeRabbit GitHub App, CodeScene/Codecov, Sentry (50k errors/mo), Stripe ($25 fee credit). |
| **Git & Runtime Artifact Sync** | Runtime-mutated status/checkpoints move to gitignored `data/runtime/` (with `results/early_warning/mlops_status.json` preserved cleanly in `scripts/update_atlas.sh` before `git pull --ff-only`), preventing deploy/revert merge conflicts. |
| **Graceful Offline / No-Secrets Fallback** | Every Django model, API, Living Hybrid RAG store, ML checkpoint gate, Feature Flag, Subscription tier, Bug-to-Release queue, and Mission Control UI runs and passes 100% of unit tests even when external secrets (`SENTRY_DSN`, `STRIPE_SECRET_KEY`, `GITHUB_DISPATCH_TOKEN`) are unset. |
| **UI & Copy Rules** | Strict zero-emoji policy across templates, JS, Python prose, and emails; full English + Arabic (`dir="rtl"`) parity; NFR-01 ranges & NFR-02 zero LLM-invented numbers. |

---

## 4. Approaches Considered

| Approach | Summary | Tradeoffs | Decision |
|---|---|---|---|
| **A. All-in-One Azure VM** | Run data/ML/RAG + local Git worktree AI coder + CodeRabbit CLI directly on the 3.8 GB Azure VM. | High OOM/CPU slowdown risk for live `atlasecon.tech` users; manual Linux CodeRabbit CLI auth upkeep. | Rejected |
| **B. Split-Brain Student-Pack Cloud Factory** | Lightweight 24/7 Data/RAG/Stage-B/Health/Mission Control on Azure VM; heavy AI Engineering, Playwright checks, ML Retraining & CodeRabbit PR reviews on 7 GB GitHub Actions using Student Pack ($0). | True 24/7 hands-off autonomy even when laptop is off; zero CPU/RAM risk on live site; clean Git + CodeRabbit PR audit trail & stateless 1-click `git revert`; $0 via Student Pack. Needs one short secret/app setup. | **Selected** |
| **C. Local Antigravity Operator + Azure Ops** | Azure handles Data/RAG; scheduled local Antigravity sessions handle code/UI/CodeRabbit builds. | Highest local IQ with zero external secrets, but engineering stops when user's PC is asleep/closed. | Rejected as primary (compatible as optional manual boost) |

---

## 5. System Architecture (Approach B — 7 Autonomous Pillars)

```mermaid
flowchart TB
    subgraph AZURE["Azure Production VM (atlasecon.tech — 2 vCPU / 3.8 GB RAM, Lightweight)"]
        direction TB
        DATA["1. Data & High-Frequency Proxy Sync\nWDI · IMF · FRED CSV · Gold/FX/Oil/Copper · 222-Country News"]
        RAG["2. Living Hybrid RAG Store\nRAGKnowledgeDocument (BM25 + 384-d cosine)\nPrecomputed neural vectors from CI + lightweight local fallback"]
        MH["7a. Multi-Horizon Forecaster & Truth Auditor\nHourly (FX/Gold/Oil) · Daily (Risk/Shock) · Monthly (CPI + MIDAS Real-Time GDP)\nLogs ForecastPredictionLog -> Compares News & Predictions vs Real Outcomes"]
        SENT["3. Bug Intake, 500 Middleware & Sentry\nTrusted non-guest Bugs + 500s -> Priority Queue\nAnonymous/Guest Bugs -> Support Email + Admin 1-Click Dispatch"]
        MC["4. Zero-Advisory Admin Mission Control (/admin-panel/)\nUnified 2-Tab Ledger (Auto-Shipped & Revertible | Reverted & History)\nResearch Leaderboard · Feature Flags · Subscription MRR · 1-Click Revert"]
    end

    subgraph GH["GitHub Student Pack Cloud Factory (spiderghoost/Atlas — 7 GB RAM Free CI)"]
        direction TB
        DISPATCH["Workflow Dispatch / Priority Queue Drainer\n(Bug Fix · Competitor GUI · Growth · Heavy ML · Quant Research)"]
        MLCI["5 & 7b. QuantResearch-Scientist & Champion-Challenger ML\nSearches arXiv / OpenAlex -> Benchmarks MIDAS / DFM / GBDT / Conformal challengers\nPromotes ONLY if out-of-sample MAE/Hit-Rate/AUC strictly beats Champion"]
        ENG["6. Autonomous Engineer & GUI Designer\nGitHub Models API (Gemini free fallback)\n+ atlas_gui_skill.md + atlas_dev_skill.md\nMandatory Reproduce-First Failing Test (for bugs)"]
        GATE["Safety Policy + Django Tests + Headless Playwright (375px/RTL/Screenshots)\n+ Fail-Closed CodeRabbit PR Review (max 2 repair loops)"]
        DEPLOY["Auto-Merge to main -> SSH Deploy to Azure\n-> Live Smoke Check -> HMAC Callback to Mission Control\n(Auto git revert if smoke fails)"]
    end

    DATA --> RAG
    DATA --> MH
    MH -->|"Verified Misses + Residuals"| MLCI
    MH -->|"News-vs-Reality Trust Scores"| RAG
    DATA -->|"HMAC warehouse export-delta"| MLCI
    MLCI -->|"Winning challenger PR + embeddings"| DEPLOY
    SENT -->|"POST repository_dispatch"| DISPATCH
    MC -->|"1-Click Revert (Git Commit or DB/ML Snapshot)"| DEPLOY
    DISPATCH --> ENG --> GATE --> DEPLOY
    DEPLOY -->|"Updates AutonomousRelease + BugReport"| MC
```

### Pillar 1: Zero-Advisory Mission Control & Unified Reversible Change Ledger
- **Backward-Compatible Model Strategy (Builder Call):** Keep `AdminAgentProposal` intact for existing ops/data auto-fixes and test compatibility, add `AutonomousRelease` and `FeatureFlag`, and unify both models inside a clean **2-tab Admin Mission Control UI** (removing the `Pending Advisory` tab completely):
  1. **Auto-Shipped & Revertible** — unified timeline of Data/ML/RAG auto-fixes (`AdminAgentProposal` + `AutonomousRelease`) and AI-engineered Git PR releases showing PR link, CodeRabbit verdict badge, Playwright/test status, live Feature Flag toggle switch, and **1-Click Revert** button.
  2. **Reverted & Audit History** — every admin-reverted, sentinel auto-reverted, or failed/needs-review item with full reason.
- **Convert Legacy Advisory Scouts to Auto-Executable Actions:**
  - `enrich_rag_corridor_profile`: deterministically synthesizes missing country trade-corridor profiles from existing ATLAS verified tables (`EMPIRICAL_GEO_FEATURES`, `COUNTRY_SEARCH_TERMS`, WDI/IMF dossiers, World Bank region/income metadata) into `RAGKnowledgeDocument` with rollback snapshot.
  - `auto_verify_track_record`: checks pending >30-day `TrackRecordEntry` rows against observed warehouse/market actuals, records verified outcomes with rollback snapshot.
  - `queue_autonomous_engineering_task`: converts high Markov page drop-offs, verified `BugReport`s, and competitor GUI findings into prioritized `AutonomousRelease` records (`critical 500s > high bugs > medium bugs > competitor GUI > growth`).
- **Priority Queue Drainer:** Tasks exceeding daily PR caps (max **2 bug-fix PRs/day**, **1 GUI/growth PR per 3 days**) remain `status="queued"` and drain automatically in priority order during the next scheduled window rather than being dropped.
- **New Models (`apps/platform_core/models.py`):**
  - `AutonomousRelease`: `release_id` (`REL-0001`), `category` (`bug_fix`, `gui_upgrade`, `competitor_feature`, `growth_monetization`, `ml_retrain`, `rag_refresh`, `data_sync`), `priority` (`1..4`), `source_bug` (nullable FK `BugReport`), `title`, `summary`, `git_branch`, `pr_number`, `pr_url`, `commit_sha`, `revert_commit_sha`, `coderabbit_status` (`pending`, `passed`, `fixed_after_review`, `blocked`, `skipped`), `coderabbit_summary`, `tests_passed`, `playwright_passed`, `smoke_check_passed`, `screenshot_before_url`, `screenshot_after_url`, `feature_flag_key`, `status` (`queued`, `building`, `reviewing`, `deployed`, `reverted`, `auto_reverted`, `needs_review`, `failed`), `rollback_snapshot`, `deployed_at`, `reverted_at`, `reverted_by`.
  - `FeatureFlag`: `key` (unique slug), `name`, `description`, `is_enabled`, `rollout_tier` (`all`, `pro`, `institutional`, `admin_only`), `created_by_agent`, `updated_at`.

### Pillar 2: Continuous Warehouse + Training Datasets + Champion-Challenger ML + Living Hybrid RAG
- **Memory-Safe Living Hybrid RAG (`RAGKnowledgeDocument` + `src/llm/living_rag.py`):**
  - Persistent SQLite knowledge store (`doc_key` unique, `doc_type` in `country_dossier | corridor_profile | news_digest | track_record_lesson | macro_release | citizen_pulse | competitor_insight | faq_qa`, `country_iso3`, `title`, `content_en`, `content_ar`, `metadata_json`, `embedding_384d`, `embedding_source` (`neural_ci` | `local_hash`), `source_updated_at`, `indexed_at`).
  - **3.8 GB VM Memory Safety (Builder Call):** Azure VM does **NOT** load PyTorch or `sentence-transformers` inside Gunicorn workers. On Azure, `living_rag.py` runs fast **BM25 + lightweight numpy cosine similarity** (~15 MB RAM) over stored `embedding_384d` vectors (using precomputed neural `ATLAS-CrisisEmbed` vectors pushed from GitHub Actions when available, with deterministic local 384-d hashed-concept fallback for brand-new rows until the next CI embedding sync).
  - Plugs into `src/llm/atlas_rag.py` to enrich LLM prompt context across all 222 economies while keeping `assess_headline_link_to_country()`'s deterministic NFR-02 causal gate intact.
- **CI-Offloaded Dataset Curation & Champion-Challenger ML Gate (`src/mlops/retrain_gate.py` + `.github/workflows/ml-retrain.yml`):**
  - **Heavy ML Offload (Builder Call):** Weekly (or triggered after major World Bank/IMF syncs), GitHub Actions (7 GB RAM, full `requirements.txt`) pulls new `MacroObservation` & verified Track Record deltas from Azure via HMAC-authenticated `GET /api/internal/warehouse/export-delta`, builds `data/training_snapshots/macro_panel_latest.parquet` and `atlas_qa_distill_latest.jsonl`, retrains **LightGBM + MAPIE Nowcasting** AND **XGBoost/LGBM Early Warning** AND refreshes neural `ATLAS-CrisisEmbed` 384-d RAG embeddings.
  - Meanwhile, Azure VM continues running lightweight scikit-learn **Stage-B Geopolitical Ridge** + **Chronic Hardship** updates daily within its 512–768 MB timer cap.
  - **Champion-vs-Challenger Gate:** Compares challenger out-of-sample metrics against `results/model_registry.json`. Backs up champion artifacts to `results/checkpoints/<timestamp>/` (gitignored locally / archived as CI artifact) and promotes ONLY when `challenger_MAE <= champion_MAE + 0.05` & `conformal_coverage >= 0.85` (Nowcasting) and `challenger_ROC_AUC >= champion_ROC_AUC - 0.005` (Early Warning). Logs an `AutonomousRelease(category="ml_retrain")` with 1-click checkpoint rollback.
- **Git & Runtime Artifact Hygiene (Builder Call):** Move mutable runtime telemetry (`mlops_status.json` updates) cleanly so `scripts/update_atlas.sh` reconciles any VM-side `results/early_warning/mlops_status.json` diff before `git pull --ff-only origin main`, guaranteeing zero deploy/revert pull conflicts.

### Pillar 3: Autonomous Bug-Fix Engineer (Trusted-Source + Reproduce-First)
- **Trust & Verification Gate (User Approved):**
  - **Auto-Dispatched Immediately:**
    1. Server-captured unhandled HTTP 500 exceptions (`AtlasErrorCaptureMiddleware` + optional `sentry-sdk` when `SENTRY_DSN` is configured) deduplicated into `BugReport(reporter_username="System-Sentinel", severity="critical")`.
    2. `BugReport`s submitted by **authenticated, verified non-guest accounts** (`email_verified=True` and `is_guest=False`, rate-limited per user).
  - **Logged + Admin 1-Click Dispatch:** `BugReport`s from anonymous landing visitors or 60s guests still save to `BugReport` and email `atlassupportmail@gmail.com` as usual, and display a 1-click **"Dispatch AI Fix"** button in `/admin-panel/` for Admin to send to the engineer queue whenever valid.
- **Mandatory Reproduce-First Loop (in GitHub Actions):**
  1. Reads `src/agents/skills/atlas_dev_skill.md` and maps `page_path` to exact views/templates/JS/routers.
  2. **Phase A (Reproduce):** Generates a targeted failing Django test reproducing the reported symptom and runs it. If the test passes already (cannot reproduce bug), the workflow **aborts cleanly** (`status="needs_review"`, posting diagnostic note on the `BugReport`) instead of hallucinating blind edits.
  3. **Phase B (Fix & Verify):** Patches minimal code, passes `safety_policy.py` (including XSS/inline-script checks), passes full `python manage.py test apps` + Playwright sanity check, opens PR, completes fail-closed CodeRabbit review, merges, deploys, runs live smoke check, and calls HMAC-signed `POST /api/internal/releases/callback` to mark `AutonomousRelease` `deployed` and `BugReport` `solved` (`solved_by="ATLAS-AutoFix"`).

### Pillar 4: Competitor Scout & Autonomous GUI/Feature Designer
- **Versioned Agent Skill Files:**
  - `src/agents/skills/atlas_gui_skill.md`: ATLAS Liquid Obsidian `#0D1117` / Alabaster `#F5F5F2` / Warm Stone `#EAE9E4` palette, 5-button design system, strict zero-emoji rule, monochrome SVG icons, full EN/AR RTL parity, responsive `375px` mobile rules, NFR-01/NFR-02 data-grounding discipline.
  - `src/agents/skills/atlas_dev_skill.md`: Django 6 + Ninja patterns, `@require_web_session`, feature-flag wrapping, TDD tests, strict file denylist.
- **Competitor Benchmark & Feature Scope (Builder Call):**
  - Runs on GitHub Actions (scheduled every 3 days or triggered from Admin Panel) using public open macro/market benchmarks (World Bank Open Data, IMF DataMapper, GoldPrice public JSON, public RSS/open pages + Playwright headless capture where publicly permitted, strictly never bypassing CAPTCHAs or logins) fused with ATLAS's own Behavioral Data Science drop-off metrics (`GET /api/internal/behavior-summary`).
  - **Strict Scope Boundary:** Competitor GUI & Growth PRs may modify templates, CSS, JS, and read-only views/endpoints backed strictly by **existing verified ATLAS warehouse/ML/RAG/live-market data** (never adding unvetted external scrapers or invented financial metrics) and must wrap new UI components behind a `FeatureFlag`.

### Pillar 5: Fail-Closed CodeRabbit Review, Hard Safety Policy & Auto-Rollback Sentinel
- **Deterministic CI Policy Gate (`src/agents/safety_policy.py`):**
  - Blocks any diff touching: `apps/platform_core/auth.py`, `apps/api/routers_auth.py`, `atlas/settings.py`, `apps/platform_core/billing.py`, `src/early_warning/crisis_labels.py`, `src/agents/safety_policy.py`, `.github/workflows/*`, `.env*`, and **any `*/migrations/*` file**.
  - Enforces: max **12 modified files**, max **800 added lines**, zero emojis across templates/JS/Python UI strings, and zero external `<script src="http...">`, `eval(`, or unsafe `innerHTML` script injections.
- **Fail-Closed CodeRabbit Gate (Builder Call):**
  - `.coderabbit.yaml` configures CodeRabbit on all `auto/*` PRs with ATLAS rules (zero emojis, EN/AR RTL, NFR-02, Django security).
  - Workflow polls `coderabbitai[bot]` review comments; if `critical` or `major` findings appear, runs up to **2 automated repair passes** + re-runs tests. If unresolved `critical`/`major` findings remain OR CodeRabbit times out/errors while `ENABLE_CODERABBIT_GATE=true`, the workflow **fails closed** (blocks auto-merge, leaves PR open, sets `AutonomousRelease.status="needs_review"`).
- **Headless Playwright Verification (CI):**
  - Boots ephemeral Django test server in GitHub Actions, runs headless Chromium across desktop (`1440x900`) and mobile (`375x812`) in EN + AR (`dir="rtl"`), checks zero console errors and zero horizontal overflow, and saves before/after screenshots to the PR / release record.
- **Live Smoke Check & 1-Click Revert:**
  - `scripts/smoke_check_live.py` checks `https://atlasecon.tech`: `/api/health` (`200`), `/` (`200`), `/pricing/` (`200`), unauthenticated `/app/` (`302` auth gate intact), and `/api/billing/plans` (`200`). Failure triggers automatic `git revert --no-edit HEAD && git push origin main` + Azure redeploy + `status="auto_reverted"`.
  - Admin clicking **Revert Release** (`POST /api/admin/releases/{release_id}/revert`) disables the linked `FeatureFlag` in `<1s` AND either executes instant local DB/RAG/ML checkpoint rollback OR dispatches `.github/workflows/revert-release.yml` to run `git revert --no-edit <commit_sha>` + Azure redeploy.

### Pillar 6: Subscription & Revenue Model Foundation (Graduation-Safe Rollout)
- **Models (`SubscriptionPlan`, `UserSubscription` in `apps/platform_core/models.py`):**
  - 4 seeded plans:
    1. `free_citizen` (`$0/mo`): Core 3D Globe, News Reels, Grocery Market, basic Ask ATLAS AI.
    2. `pro_household` (`$4.99/mo` / `149 EGP/mo`): Unlimited Ask ATLAS AI + Living RAG deep briefs, Telegram daily alerts, price alerts, full seasonal & savings simulations.
    3. `institutional_analyst` (`$29/mo`): Full API docs, CSV/PDF macro exports, What-If & Shock Studio, unlimited Watchlists & SHAP alerts (grants analyst entitlement cleanly when paywalls are enabled).
    4. `university_campus` (`$99/mo per organization`): **Attached via nullable FK to `Organization`** so all provisioned Org Admins, Teachers, and Students in that organization automatically inherit access without individual billing rows.
- **Graduation-Safe Entitlement Flag (User Approved):**
  - Seeded `FeatureFlag(key="enforce_subscription_paywalls", is_enabled=False)`.
  - When `False` (default for MIU graduation defense), all existing features and demo accounts remain 100% unlocked while `/pricing/`, Stripe Checkout/Webhooks (`apps/platform_core/billing.py` + `apps/api/routers_billing.py`), plan selection, and Admin MRR KPIs work live!
  - When flipped to `True` in `/admin-panel/`, paywall checks activate cleanly for Free Citizen accounts while `admin`, `*_demo` accounts, and active `university_campus` organizations remain exempt.
- **Public `/pricing/` Page:** Accessible directly from Landing and Sidebar without blocking unauthenticated visitors (while keeping all workspace routes `/app/`, `/globe/`, `/analytics/`, etc. strictly behind `@require_web_session`).

### Pillar 7: Autonomous Quant Research Scientist, Multi-Horizon Real-Time GDP/Market Forecaster & News-vs-Reality Auditor
- **Real-Time Multi-Horizon Prediction Ladder (`src/forecasting/multi_horizon.py` + `ForecastPredictionLog` model):**
  - Solves the annual data-lag problem by running four synchronized horizons backed strictly by real open data (zero invented numbers, NFR-01 90% conformal ranges):
    1. **Hourly Horizon (`1h` / `4h`):** Live FX (`USD/EGP`, `USD/TRY`, `EUR/USD`), 24K/21K Gold, Brent Oil, and Global Wheat using online ARX + breaking-news shock impulse features (runs in milliseconds on Azure VM).
    2. **Daily Horizon (`24h` / `7d`):** Country Risk Pulse, Local Staple Basket Pressure, and Market Volatility Regime incorporating 24h news sentiment velocity & commodity spreads.
    3. **Monthly & Real-Time GDP Proxy Horizon (`30d` / Current-Quarter GDPNow-style):** Mixed-Frequency **MIDAS / Bridge Equation Nowcaster** estimating **Real-Time GDP Growth** and **Monthly CPI** ahead of official statistical releases by fusing open high-frequency indicators: FRED public CSV macro series (`GDPC1`, `INDPRO`, `CPIAUCSL`, `DCOILBRENTEU`, `DTWEXBGS`), Industrial Copper (`HG=F` — global output proxy), Brent Oil, Local FX stress, Country Equity ETF proxies, IMF/WDI baselines, and 222-country News Economic Activity Index (EPU-style).
    4. **Annual / Multi-Year Horizon (`2027`–`2028`):** Existing LightGBM + MAPIE recursive nowcaster & XGBoost Early Warning classifier continuously upgraded by Champion-vs-Challenger tournaments.
- **Closed-Loop News-vs-Reality Truth Auditor (`src/forecasting/truth_auditor.py`):**
  - Every prediction generated across all 4 horizons is immutably logged in `ForecastPredictionLog` (`horizon`, `country_iso3`, `target_metric`, `predicted_low`, `predicted_mid`, `predicted_high`, `actual_value`, `predicted_at`, `target_due_at`, `verified_at`, `within_band`, `direction_correct`, `abs_error`, `triggering_news_ids`, `news_signal_direction`, `news_matched_reality`, `model_version`).
  - Automatically runs every hour/day to resolve matured predictions against real observed market prices and official macro actuals—explicitly computing **News Claim vs. Real Outcome** accuracy!
  - **Self-Improving Feedback Loop:**
    1. Publishes live rolling **Hourly / Daily / Monthly / Real-Time GDP Accuracy & News-vs-Reality Verification** scorecards directly on `/trust/` (Track Record) and `/analytics/` so users see transparent, real-time proof of why ATLAS is trustworthy.
    2. Dynamically calibrates `NewsSourceConfig` empirical predictive reliability scores (with rollback snapshots) so hype sources that repeatedly fail to match real outcomes carry lower shock weight while accurate institutional sources gain signal weight.
    3. Feeds verified misses & error residuals into `Living Hybrid RAG` (as `track_record_lesson` docs) and triggers `QuantResearch-Scientist` when rolling error degrades!
- **Autonomous Quant Research Scientist (`src/forecasting/quant_researcher.py` + `ResearchExperiment` model + `.github/workflows/quant-research.yml`):**
  - Runs weekly on 7 GB GitHub Actions runners (or triggered on-demand from Admin / error-spike alert):
    1. Queries **arXiv API** (`q-fin.EC`, `econ.EM`, `stat.ML`) and **OpenAlex API** (100% free, zero API keys) for latest econometric & ML forecasting papers (MIDAS, Dynamic Factor Models, Conformal Quantile Regression, News-Augmented GBDT, Adaptive Online Ensembles).
    2. Logs each discovered method & citation in `ResearchExperiment` (`experiment_id`, `paper_title`, `paper_url`, `hypothesis`, `horizon`, `challenger_algorithm`, `champion_mae`, `challenger_mae`, `champion_hit_rate`, `challenger_hit_rate`, `band_coverage_pct`, `verdict`: `promoted | rejected | reverted`, `pr_url`).
    3. Executes real time-purged out-of-sample walk-forward backtests comparing **Champion vs. Challenger** across real ATLAS historical & matured `ForecastPredictionLog` data.
    4. **Strict Promotion Gate:** Promotes a challenger algorithm ONLY if it beats the Champion on out-of-sample MAE/RMSE AND maintains ≥85% conformal band coverage with zero data leakage—opening an automated PR reviewed by **CodeRabbit**, updating the production model registry, and exposing a **1-Click Revert** in `/admin-panel/`!

---

## 6. Summary of Technical Calls Made (For Your Review)

During the builder review check, I settled these 5 engineering details directly (all reflected in Section 5 above):
1. **Heavy ML Retraining & Neural Embeddings Offloaded to GitHub Actions:** Keeps your 3.8 GB Azure VM free of PyTorch/LightGBM/XGBoost RAM overhead while still getting full 384-d `ATLAS-CrisisEmbed` RAG vectors and weekly Champion-Challenger retraining on free 7 GB CI runners.
2. **Git Runtime Hygiene:** `scripts/update_atlas.sh` reconciles VM-mutated `mlops_status.json` before `git pull --ff-only`, and checkpoints live under gitignored `data/runtime/` so deploys/reverts never hit Git merge conflicts.
3. **Fail-Closed CodeRabbit + Zero Autonomous Migrations:** If CodeRabbit times out or still flags `critical`/`major` issues after 2 repair loops, the PR stops for human review instead of merging. Blocking `*/migrations/*` in autonomous PRs guarantees 1-click `git revert` is always 100% clean in SQLite.
4. **Playwright in CI & Verified-Data Boundary for GUI PRs:** Headless Chromium runs in GitHub Actions (not Azure) for 375px/RTL/screenshot checks, and Competitor GUI PRs only build atop existing verified ATLAS data (preserving NFR-02).
5. **Backward-Compatible Ledger + Priority Queue:** Keeps `AdminAgentProposal` working alongside `AutonomousRelease` in a unified 2-tab Admin Mission Control (hiding `Pending Advisory`), and queues overflow PRs by priority (`critical 500s` first) instead of dropping them.

---

## 7. Phased Delivery Roadmap (4 Independently Testable Phases)

1. **Phase 1 — Zero-Advisory Control Plane & Error Sentinel:** `AutonomousRelease` + `FeatureFlag` models, `AtlasErrorCaptureMiddleware` + optional `sentry-sdk`, auto-executable RAG corridor & Track Record actions, trusted Bug-to-Release dispatch queue, unified 2-tab Admin Mission Control with Feature Flags & 1-click Revert.
2. **Phase 2 — Living Hybrid RAG, Multi-Horizon Real-Time GDP/Market Forecaster, News-vs-Reality Truth Auditor & Champion-Challenger ML Gate:** `RAGKnowledgeDocument`, `ForecastPredictionLog`, and `ResearchExperiment` models; memory-safe BM25/384-d `living_rag.py` wired into `atlas_rag.py`; `multi_horizon.py` (Hourly/Daily/Monthly + MIDAS Real-Time GDP Proxy nowcaster); `truth_auditor.py` (automated News-vs-Reality & Prediction-vs-Actual verification + source credibility calibration + `/trust/` live scorecards); HMAC warehouse delta export; `retrain_gate.py` & `quant_researcher.py` (arXiv/OpenAlex literature scout + walk-forward Champion-vs-Challenger backtester + checkpoint rollback); and `.github/workflows/ml-retrain.yml` + `.github/workflows/quant-research.yml`.
3. **Phase 3 — Subscription & Revenue Foundation:** `SubscriptionPlan` + `UserSubscription` (supporting Organization-level `university_campus`), `apps/platform_core/billing.py` (Stripe Checkout + webhook + sandbox fallback), public `/pricing/` page, off-by-default `enforce_subscription_paywalls` Feature Flag, and Admin MRR dashboard.
4. **Phase 4 — GitHub Actions Cloud Engineer, Competitor GUI Designer & CodeRabbit Factory:** `src/agents/safety_policy.py`, `src/agents/skills/atlas_gui_skill.md`, `src/agents/skills/atlas_dev_skill.md`, `src/agents/competitor_scout.py`, `src/agents/autonomous_engineer.py`, `.coderabbit.yaml`, `.github/workflows/autonomous-engineer.yml`, `.github/workflows/revert-release.yml`, `scripts/smoke_check_live.py`, and `scripts/update_atlas.sh` runtime hygiene.

---

## 8. One-Time User Setup to Activate Cloud Factory (After Phase 4 Deploys)

All 4 phases build, run, and pass 100% of unit tests with zero secrets. To turn on live 24/7 cloud PRs & billing on `atlasecon.tech`:
1. Install the free **CodeRabbit GitHub App** on `spiderghoost/Atlas`.
2. Add GitHub Actions Secrets on `spiderghoost/Atlas`: `AZURE_VM_HOST`, `AZURE_VM_SSH_KEY`, `ATLAS_AUTOMATION_SECRET`, plus optional `GEMINI_API_KEY` (backup to free GitHub Models).
3. Add to Azure VM `/home/azureuser/Atlas/.env`: `ATLAS_AUTOMATION_SECRET`, `GITHUB_DISPATCH_TOKEN` (fine-grained PAT for `spiderghoost/Atlas`), plus optional Student Pack `SENTRY_DSN` and `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET`.

---

## 9. What's Left to the Builder

- Exact HTML/CSS styling of `/pricing/` cards and Admin Release Ledger rows (must match `studio.css`, zero emojis, EN/AR RTL, responsive down to 375px).
- Exact BM25 tokenization parameters and top-K tuning inside `src/llm/living_rag.py`.
- Exact polling intervals when waiting for `coderabbitai[bot]` review completion in `autonomous_engineer.py`.
- Exact migration numbering (`0008_...`) and Django admin registrations.
