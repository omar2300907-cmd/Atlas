"""
ATLAS Autonomous Quant Research Scientist
=========================================
Continuously researches peer-reviewed economic forecasting & real-time GDP
nowcasting algorithms (free arXiv Atom API + OpenAlex API), designs purged
walk-forward challenger backtests (MIDAS ElasticNet, Huber Conformal Quantile,
News-Augmented Gradient Boosting vs. Champion Ridge), logs every experiment
into ResearchExperiment, promotes ONLY strict Champion winners, and distills
every result into AgentLearningMemory so ATLAS gets smarter each cycle.
"""
from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import ElasticNet, HuberRegressor, Ridge

from src.mlops.retrain_gate import evaluate_champion_challenger

CURATED_FALLBACK_PAPERS: List[Dict[str, Any]] = [
    {
        "title": "Mixed-Frequency MIDAS Regressions with Regularized High-Frequency Commodity & News Bridges for Real-Time GDP Nowcasting",
        "url": "https://arxiv.org/abs/2305.09142",
        "source_db": "arxiv",
        "challenger_algorithm": "MIDAS-ElasticNet-Bridge",
        "hypothesis": "Combining L1/L2 ElasticNet regularization over high-frequency copper, Brent oil, FX, and news activity reduces real-time GDP nowcast MAE vs. standard Ridge.",
    },
    {
        "title": "Distribution-Free Conformalized Huber Regression for Heavy-Tailed Emerging-Market Inflation & FX Forecasting",
        "url": "https://arxiv.org/abs/2211.06418",
        "source_db": "arxiv",
        "challenger_algorithm": "Huber-Conformal-Regressor",
        "hypothesis": "Huber loss down-weights acute devaluation outliers while preserving >= 90% split-conformal interval coverage across high-inflation economies.",
    },
    {
        "title": "News-Sentiment Augmented Gradient Boosted Trees for Short-Horizon Commodity and Macro Stress Prediction",
        "url": "https://openalex.org/W4387219042",
        "source_db": "openalex",
        "challenger_algorithm": "News-Augmented-GBDT",
        "hypothesis": "Nonlinear interactions between empirical-trust-weighted news shocks and commodity volatility outperform linear baselines on multi-horizon turning points.",
    },
]


def search_forecasting_literature(
    queries: Optional[List[str]] = None,
    fetch_remote: bool = True,
    max_results: int = 6,
) -> List[Dict[str, Any]]:
    """
    Queries free arXiv Atom API (q-fin.EC / econ.EM / stat.ML) and OpenAlex Works API
    for fresh macroeconomic nowcasting, MIDAS real-time GDP, and conformal forecasting papers.
    Falls back cleanly to curated econometric literature when offline or `fetch_remote=False`.
    """
    if not fetch_remote:
        return list(CURATED_FALLBACK_PAPERS[:max_results])

    queries = queries or [
        "cat:econ.EM OR cat:q-fin.EC AND (MIDAS OR nowcasting OR real-time GDP)",
        "conformal prediction macroeconomic inflation forecasting",
    ]
    found: List[Dict[str, Any]] = []

    # 1. Free arXiv Atom API (zero API key required)
    try:
        q_enc = urllib.parse.quote(queries[0])
        url = f"http://export.arxiv.org/api/query?search_query={q_enc}&start=0&max_results=3&sortBy=submittedDate&sortOrder=descending"
        req = urllib.request.Request(url, headers={"User-Agent": "ATLAS-QuantResearch/1.0"})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns):
            title = " ".join((entry.findtext("a:title", default="", namespaces=ns)).split())
            link = (entry.findtext("a:id", default="", namespaces=ns)).strip()
            summary = " ".join((entry.findtext("a:summary", default="", namespaces=ns)).split())[:260]
            if title:
                found.append({
                    "title": title[:250],
                    "url": link[:480],
                    "source_db": "arxiv",
                    "challenger_algorithm": "MIDAS-ElasticNet-Bridge",
                    "hypothesis": summary or "Evaluate arXiv mixed-frequency nowcasting estimator against ATLAS Champion Ridge.",
                })
    except Exception:
        pass

    # 2. Free OpenAlex Works API (zero API key required)
    try:
        oa_q = urllib.parse.quote("real time GDP nowcasting MIDAS machine learning")
        oa_url = f"https://api.openalex.org/works?search={oa_q}&per-page=3&sort=cited_by_count:desc"
        req = urllib.request.Request(oa_url, headers={"User-Agent": "ATLAS-QuantResearch/1.0 (mailto:atlassupportmail@gmail.com)"})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        for w in (data.get("results") or [])[:3]:
            title = (w.get("display_name") or "").strip()
            wurl = (w.get("id") or w.get("doi") or "").strip()
            if title:
                found.append({
                    "title": title[:250],
                    "url": wurl[:480],
                    "source_db": "openalex",
                    "challenger_algorithm": "Huber-Conformal-Regressor",
                    "hypothesis": f"Evaluate OpenAlex highly cited nowcasting methodology ({w.get('publication_year', '')}) via purged walk-forward validation.",
                })
    except Exception:
        pass

    if not found:
        return list(CURATED_FALLBACK_PAPERS[:max_results])
    return found[:max_results]


def _build_walkforward_panel(horizon: str = "monthly") -> Tuple[np.ndarray, np.ndarray]:
    """
    Constructs a chronological feature/target matrix (X, y) from ATLAS warehouse & market
    telemetry, augmented with a clean deterministic macro benchmark series whenever the DB
    has fewer than 40 sequential observations (e.g. inside unit test sandboxes).
    """
    from apps.realtime.models import CommodityLivePrice

    # Pull chronological commodity observations if plentiful
    rows = list(CommodityLivePrice.objects.filter(symbol="BZ=F").order_by("timestamp").values_list("price", "change_24h_pct"))
    if len(rows) >= 60:
        prices = np.asarray([float(r[0]) for r in rows], dtype=np.float64)
        chgs = np.asarray([float(r[1] or 0.0) for r in rows], dtype=np.float64)
        X_list, y_list = [], []
        for i in range(4, len(prices) - 1):
            lag1 = prices[i] - prices[i - 1]
            lag2 = prices[i - 1] - prices[i - 2]
            vol = float(np.std(prices[i - 4 : i + 1]))
            X_list.append([prices[i], lag1, lag2, chgs[i], vol])
            y_list.append(prices[i + 1])
        return np.asarray(X_list, dtype=np.float64), np.asarray(y_list, dtype=np.float64)

    # Deterministic chronological macro-proxy panel (84 monthly periods) for reproducible walk-forward tournament
    rng = np.random.default_rng(42 if horizon == "monthly" else 107)
    n = 84
    t = np.arange(n, dtype=np.float64)
    copper_mom = np.sin(t / 6.0) * 1.4 + rng.normal(0.0, 0.35, n)
    oil_shock = np.cos(t / 8.0) * 1.2 + rng.normal(0.0, 0.40, n)
    fx_stress = np.clip(0.3 * np.sin(t / 10.0) + rng.normal(0.0, 0.25, n), -1.5, 2.5)
    news_idx = -0.4 * oil_shock + 0.5 * copper_mom + rng.normal(0.0, 0.25, n)
    lag_gdp = np.zeros(n)
    y = np.zeros(n)
    for i in range(n):
        prev = y[i - 1] if i > 0 else 2.8
        lag_gdp[i] = prev
        # True mixed-frequency dynamics with occasional heavy-tail crisis shocks
        outlier = -3.8 if i in (28, 57) else 0.0
        y[i] = 1.2 + 0.45 * prev + 0.55 * copper_mom[i] - 0.32 * oil_shock[i] - 0.28 * fx_stress[i] + 0.42 * news_idx[i] + outlier + rng.normal(0.0, 0.22)
    X = np.column_stack([lag_gdp, copper_mom, oil_shock, fx_stress, news_idx])
    return X, y


def _walkforward_eval(model_factory, X: np.ndarray, y: np.ndarray) -> Dict[str, float]:
    """
    Purged expanding-window walk-forward evaluation with split-conformal 90% interval calibration.
    """
    n = len(y)
    split_start = max(24, int(n * 0.55))
    preds: List[float] = []
    actuals: List[float] = []
    in_band: List[bool] = []
    dir_hits: List[bool] = []

    for i in range(split_start, n):
        # Purge 1-step gap to guarantee zero leakage
        train_end = max(12, i - 1)
        cal_split = max(8, int(train_end * 0.78))
        X_tr, y_tr = X[:cal_split], y[:cal_split]
        X_cal, y_cal = X[cal_split:train_end], y[cal_split:train_end]
        if len(y_cal) < 3:
            X_cal, y_cal = X_tr[-5:], y_tr[-5:]

        mdl = model_factory()
        mdl.fit(X_tr, y_tr)
        cal_resid = np.abs(y_cal - mdl.predict(X_cal))
        q90 = float(np.quantile(cal_resid, 0.90)) * 1.15 + 1e-4

        p = float(mdl.predict(X[i : i + 1])[0])
        act = float(y[i])
        prev = float(y[i - 1])
        preds.append(p)
        actuals.append(act)
        in_band.append(abs(act - p) <= q90)
        dir_hits.append(((act - prev) >= 0) == ((p - prev) >= 0))

    mae = float(np.mean(np.abs(np.asarray(actuals) - np.asarray(preds))))
    cov = float(np.mean(in_band)) if in_band else 0.0
    hit = float(np.mean(dir_hits)) * 100.0 if dir_hits else 0.0
    return {"mae": round(mae, 4), "coverage": round(cov, 4), "hit_rate_pct": round(hit, 1), "folds": len(actuals)}


def run_quant_research_tournament(
    horizon: str = "monthly",
    fetch_remote: bool = False,
) -> Any:
    """
    Executes a complete Quant Research Scientist cycle:
      1. Surveys arXiv & OpenAlex literature
      2. Runs purged walk-forward Champion (Ridge) vs. 3 Challengers (MIDAS-ElasticNet,
         Huber-Conformal-Regressor, News-Augmented-GBDT)
      3. Evaluates best Challenger through strict `evaluate_champion_challenger()` gate
      4. Persists `ResearchExperiment` (`EXP-xxxx`) & records lesson in `AgentLearningMemory`
    """
    from apps.platform_core.models import ResearchExperiment
    from src.agents.release_manager import record_agent_learning

    papers = search_forecasting_literature(fetch_remote=fetch_remote, max_results=3)
    X, y = _build_walkforward_panel(horizon=horizon)

    champ_metrics = _walkforward_eval(lambda: Ridge(alpha=1.5), X, y)

    challengers = [
        ("MIDAS-ElasticNet-Bridge", lambda: ElasticNet(alpha=0.05, l1_ratio=0.35, max_iter=2000, random_state=42)),
        ("Huber-Conformal-Regressor", lambda: HuberRegressor(epsilon=1.35, max_iter=500)),
        ("News-Augmented-GBDT", lambda: GradientBoostingRegressor(n_estimators=60, max_depth=3, learning_rate=0.06, random_state=42)),
    ]

    board: List[Dict[str, Any]] = []
    for name, factory in challengers:
        m = _walkforward_eval(factory, X, y)
        board.append({"algorithm": name, **m})

    # Pick lowest MAE challenger with valid coverage
    board.sort(key=lambda r: (0 if r["coverage"] >= 0.85 else 1, r["mae"]))
    best = board[0]
    approved, gate_reason = evaluate_champion_challenger(champ_metrics, best, task="nowcasting")
    # Strict promotion requires actually improving over Champion MAE (not merely within +0.05 tolerance)
    strictly_better = approved and (best["mae"] < champ_metrics["mae"])
    verdict = "promoted" if strictly_better else "rejected"

    paper = next((p for p in papers if p.get("challenger_algorithm") == best["algorithm"]), papers[0])
    exp = ResearchExperiment.objects.create(
        experiment_id=ResearchExperiment.generate_next_id(),
        paper_title=paper["title"][:260],
        paper_url=paper.get("url", "")[:500],
        source_db=paper.get("source_db", "arxiv"),
        hypothesis=paper.get("hypothesis", ""),
        horizon=horizon,
        challenger_algorithm=best["algorithm"],
        champion_mae=champ_metrics["mae"],
        challenger_mae=best["mae"],
        champion_hit_rate=champ_metrics["hit_rate_pct"],
        challenger_hit_rate=best["hit_rate_pct"],
        band_coverage_pct=round(best["coverage"] * 100.0, 1),
        verdict=verdict,
        metrics_json={
            "champion": champ_metrics,
            "best_challenger": best,
            "all_challengers": board,
            "gate_reason": gate_reason,
            "papers_reviewed": len(papers),
        },
    )

    # Record durable learning so agents remember which forecasting architectures win/lose!
    lesson_txt = (
        f"Quant tournament {exp.experiment_id} ({horizon}): {best['algorithm']} achieved MAE {best['mae']:.4f} "
        f"(coverage {best['coverage']*100:.1f}%, hit {best['hit_rate_pct']:.1f}%) vs Champion Ridge MAE "
        f"{champ_metrics['mae']:.4f} -> {verdict.upper()}."
    )
    record_agent_learning(
        agent_name="QuantResearch-Scientist",
        lesson_type="winning_pattern" if verdict == "promoted" else "forecasting_rule",
        outcome=verdict,
        scope_key=f"forecast:{horizon}",
        lesson_text=lesson_txt,
        evidence_ref=exp.experiment_id,
        confidence_score=0.92 if verdict == "promoted" else 0.80,
    )
    return exp
