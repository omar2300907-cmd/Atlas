"""
ATLAS Training Dataset Curator & Champion-vs-Challenger ML Gate
===============================================================
1. Exports clean, reproducible training snapshots:
   - `macro_panel_latest.parquet` (plus `.csv` fallback if pyarrow is absent)
   - `atlas_qa_distill_latest.jsonl` (verified TrackRecord + RAG + AgentLearningMemory)
2. Enforces strict non-regression Champion-vs-Challenger promotion rules:
   - Nowcasting: challenger_mae <= champion_mae + 0.05 AND challenger_coverage >= 0.85
   - Early Warning: challenger_roc_auc >= champion_roc_auc - 0.005 AND >= 0.70
3. Atomically backs up Champion artifacts to a timestamped checkpoint BEFORE promoting,
   and restores exact prior bytes cleanly via `restore_ml_checkpoint()`.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def build_training_snapshots(out_dir: Path) -> Dict[str, Any]:
    """Curates clean tabular macro panel & Q&A distillation JSONL datasets for ML/RAG retraining."""
    from apps.platform_core.models import (
        AgentLearningMemory,
        ForecastPredictionLog,
        RAGKnowledgeDocument,
        TrackRecordEntry,
    )
    from apps.warehouse.models import MacroObservation

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()

    obs_rows = list(
        MacroObservation.objects.filter(value__isnull=False)
        .values("country_id", "indicator_id", "year", "value", "source", "is_imputed")
        .order_by("country_id", "indicator_id", "year")[:25000]
    )

    macro_csv = out_dir / "macro_panel_latest.csv"
    with macro_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["country_id", "indicator_id", "year", "value", "source", "is_imputed"])
        w.writeheader()
        for r in obs_rows:
            w.writerow(r)

    macro_path = macro_csv
    try:
        import pandas as pd
        df = pd.DataFrame(obs_rows)
        pq = out_dir / "macro_panel_latest.parquet"
        df.to_parquet(pq, index=False)
        macro_path = pq
    except Exception:
        macro_path = macro_csv

    # Curate grounded Q&A & lesson distillation dataset
    qa_path = out_dir / "atlas_qa_distill_latest.jsonl"
    qa_records: List[Dict[str, Any]] = []

    for tr in TrackRecordEntry.objects.all()[:200]:
        qa_records.append({
            "type": "track_record",
            "country_iso3": tr.country_iso3,
            "prompt": f"What happened with ATLAS forecast for {tr.country_iso3} {tr.category} on {tr.prediction_date}?",
            "response": (
                f"{tr.predicted_summary_en} (range {tr.predicted_low}..{tr.predicted_high}{tr.unit}); "
                f"actual {tr.actual_value}{tr.unit} ({tr.outcome_status}). {tr.lesson_learned_en}"
            ),
        })

    for fc in ForecastPredictionLog.objects.filter(verified_at__isnull=False)[:200]:
        qa_records.append({
            "type": "forecast_audit",
            "country_iso3": fc.country_iso3,
            "horizon": fc.horizon,
            "prompt": f"Evaluate {fc.horizon} forecast for {fc.country_iso3} {fc.target_metric}.",
            "response": (
                f"Predicted {fc.predicted_mid:.2f} [{fc.predicted_low:.2f}..{fc.predicted_high:.2f}] "
                f"vs observed {fc.actual_value:.2f}; within_band={fc.within_band}, news_matched={fc.news_matched_reality}."
            ),
        })

    for mem in AgentLearningMemory.objects.filter(is_active=True)[:150]:
        qa_records.append({
            "type": "agent_learning",
            "lesson_type": mem.lesson_type,
            "scope_key": mem.scope_key,
            "prompt": f"What rule should {mem.agent_name} follow for {mem.scope_key}?",
            "response": mem.lesson_text,
        })

    for doc in RAGKnowledgeDocument.objects.all()[:250]:
        qa_records.append({
            "type": "rag_document",
            "doc_type": doc.doc_type,
            "country_iso3": doc.country_iso3,
            "prompt": doc.title,
            "response": doc.content_en[:1200],
        })

    with qa_path.open("w", encoding="utf-8") as f:
        for rec in qa_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "generated_at": now_iso,
        "macro_rows": len(obs_rows),
        "qa_rows": len(qa_records),
        "macro_path": str(macro_path),
        "macro_csv_path": str(macro_csv),
        "qa_path": str(qa_path),
    }


def evaluate_champion_challenger(
    champion_metrics: Dict[str, Any],
    challenger_metrics: Dict[str, Any],
    task: str = "nowcasting",
) -> Tuple[bool, str]:
    """
    Strict non-regression gate preventing degraded ML models from overwriting production.
    """
    t = (task or "nowcasting").strip().lower()
    if t == "early_warning":
        champ_auc = float(champion_metrics.get("roc_auc", 0.0))
        chall_auc = float(challenger_metrics.get("roc_auc", 0.0))
        if not (math.isfinite(champ_auc) and math.isfinite(chall_auc)):
            return False, "Rejected: non-finite (NaN/inf) ROC-AUC metric detected."
        if chall_auc < 0.70:
            return False, f"Rejected: challenger ROC-AUC {chall_auc:.4f} below minimum floor 0.7000."
        if chall_auc < champ_auc - 0.005:
            return False, f"Rejected: challenger ROC-AUC {chall_auc:.4f} regressed vs champion {champ_auc:.4f}."
        return True, f"Approved: challenger ROC-AUC {chall_auc:.4f} meets/beats champion {champ_auc:.4f}."

    # Default: nowcasting / multi-horizon regression with conformal coverage check
    champ_mae = float(champion_metrics.get("mae", 999.0))
    chall_mae = float(challenger_metrics.get("mae", 999.0))
    chall_cov = float(challenger_metrics.get("coverage", 0.0))

    if not (math.isfinite(champ_mae) and math.isfinite(chall_mae) and math.isfinite(chall_cov)):
        return False, "Rejected: non-finite (NaN/inf) MAE or coverage metric detected."
    if chall_cov < 0.85:
        return False, f"Rejected: challenger 90% conformal coverage {chall_cov:.3f} dropped below 0.850."
    if chall_mae > champ_mae + 0.05:
        return False, f"Rejected: challenger MAE {chall_mae:.4f} worse than champion {champ_mae:.4f} (+0.05 tol)."
    return True, f"Approved: challenger MAE {chall_mae:.4f} vs champion {champ_mae:.4f} with coverage {chall_cov:.3f}."


def backup_and_promote_artifacts(
    artifact_paths: List[Path],
    staged_paths: Dict[str, Path],
    checkpoint_root: Path,
    approved: bool,
) -> Dict[str, Any]:
    """
    Atomically backs up current Champion artifacts into a timestamped checkpoint folder
    and promotes Challenger artifacts ONLY when `approved=True`.
    """
    if not approved:
        return {"promoted": False, "checkpoint_dir": None, "files_promoted": 0}

    checkpoint_root = Path(checkpoint_root)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cp_dir = checkpoint_root / f"ckpt_{stamp}"
    cp_dir.mkdir(parents=True, exist_ok=True)

    backed_up = 0
    for ap in artifact_paths:
        ap = Path(ap)
        if ap.exists():
            shutil.copy2(ap, cp_dir / ap.name)
            backed_up += 1

    promoted = 0
    for ap in artifact_paths:
        ap = Path(ap)
        staged = staged_paths.get(ap.name)
        if staged and Path(staged).exists():
            ap.parent.mkdir(parents=True, exist_ok=True)
            tmp = ap.with_suffix(ap.suffix + ".tmp")
            shutil.copy2(staged, tmp)
            tmp.replace(ap)
            promoted += 1

    return {
        "promoted": True,
        "checkpoint_dir": str(cp_dir),
        "files_backed_up": backed_up,
        "files_promoted": promoted,
    }


def restore_ml_checkpoint(checkpoint_dir: Path, target_dir: Path) -> int:
    """Restores exact prior Champion artifact bytes from a backup checkpoint directory."""
    checkpoint_dir = Path(checkpoint_dir)
    target_dir = Path(target_dir)
    if not checkpoint_dir.exists():
        return 0
    target_dir.mkdir(parents=True, exist_ok=True)
    restored = 0
    for src in checkpoint_dir.iterdir():
        if src.is_file():
            dst = target_dir / src.name
            tmp = dst.with_suffix(dst.suffix + ".tmp")
            shutil.copy2(src, tmp)
            tmp.replace(dst)
            restored += 1
    return restored
