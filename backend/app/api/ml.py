"""
ML Inference Endpoints — Failure Risk Prediction.

Exposes the XGBoost failure-risk model via REST.
Also triggers auto-enrichment of the in-memory task store on demand.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from datetime import date

from app.ml.failure_risk_model import (
    predict_failure_risk,
    predict_failure_risks_batch,
    ensure_model_ready,
    train_model,
)
from app.api.data import get_data_store
from app.auth.jwt_handler import get_current_user
from app.auth.models import User, UserRole

router = APIRouter()


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------

class SinglePredictRequest(BaseModel):
    task_id: str


class BatchEnrichRequest(BaseModel):
    force_retrain: bool = False


class PredictionResult(BaseModel):
    task_id: str
    failure_risk: int
    confidence: str  # HIGH / MEDIUM / LOW band


class BatchEnrichResult(BaseModel):
    model_config = {"protected_namespaces": ()}
    enriched_count: int
    model_status: str
    sample_predictions: List[PredictionResult]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _confidence_band(score: int) -> str:
    if score >= 70:
        return "HIGH"
    if score >= 40:
        return "MEDIUM"
    return "LOW"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/status", summary="ML model readiness check")
def ml_status():
    """Check whether the XGBoost model is trained and ready."""
    from app.ml.failure_risk_model import _DEPS_AVAILABLE, _MODEL_PATH
    import os
    return {
        "deps_available": _DEPS_AVAILABLE,
        "model_trained": os.path.exists(_MODEL_PATH),
        "model_path": _MODEL_PATH,
        "description": "XGBoost failure-risk regressor (failure_risk 0–100)",
    }


@router.post("/train", summary="Train or retrain the failure-risk model")
def trigger_train(
    force_retrain: bool = False,
    current_user: User = Depends(get_current_user),
):
    """
    Train the XGBoost model on synthetic data.
    Idempotent — skips training if model already exists unless force_retrain=True.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only ADMIN can train the ML model.")
    success = train_model(force_retrain=force_retrain)
    if not success:
        raise HTTPException(
            status_code=503,
            detail="ML dependencies (xgboost, scikit-learn) not installed. "
                   "Run: pip install xgboost scikit-learn joblib",
        )
    return {"status": "trained", "force_retrain": force_retrain}


@router.post("/predict/{task_id}", response_model=PredictionResult,
             summary="Predict failure risk for a single task")
def predict_single(task_id: str):
    """
    Run the XGBoost model for a single task from the in-memory store.
    Returns failure_risk score (0–100) and confidence band.
    """
    store = get_data_store()
    tasks = store.get("tasks", [])
    assets = store.get("assets", [])

    task = next((t for t in tasks if t.task_id == task_id), None)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    asset = next((a for a in assets if a.asset_id == task.asset_id), None)
    risk = predict_failure_risk(task, asset)

    return PredictionResult(
        task_id=task_id,
        failure_risk=risk,
        confidence=_confidence_band(risk),
    )


@router.post("/enrich-all", response_model=BatchEnrichResult,
             summary="Batch-predict and store failure_risk for all open tasks")
def enrich_all_tasks(
    req: BatchEnrichRequest = BatchEnrichRequest(),
    current_user: User = Depends(get_current_user),
):
    """
    Runs XGBoost inference on every task in the in-memory store
    and updates each task's failure_risk field in-place.

    This is the integration point between the ML layer and the
    priority engine — after enrichment, priority scores become
    more accurate because failure_risk is no longer null.
    """
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(status_code=403, detail="Only ADMIN or COA_TRAFFIC can enrich tasks.")

    if req.force_retrain and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only ADMIN can force ML retraining.")

    if req.force_retrain:
        train_model(force_retrain=True)

    store = get_data_store()
    tasks = store.get("tasks", [])
    assets = store.get("assets", [])

    if not tasks:
        raise HTTPException(status_code=400, detail="No tasks in store. Call POST /api/data/generate first.")

    # Batch predict
    risk_map = predict_failure_risks_batch(tasks, assets)

    # Update in-memory tasks in-place
    updated = []
    for i, task in enumerate(tasks):
        if task.task_id in risk_map:
            store["tasks"][i] = task.model_copy(update={"failure_risk": risk_map[task.task_id]})
            updated.append(task.task_id)

    # Build sample preview (top 5 highest risk)
    sample_ids = sorted(risk_map, key=lambda tid: risk_map[tid], reverse=True)[:5]
    sample = [
        PredictionResult(
            task_id=tid,
            failure_risk=risk_map[tid],
            confidence=_confidence_band(risk_map[tid]),
        )
        for tid in sample_ids
    ]

    # Determine model status
    from app.ml.failure_risk_model import _DEPS_AVAILABLE, _MODEL_PATH
    import os
    model_status = "xgboost" if (_DEPS_AVAILABLE and os.path.exists(_MODEL_PATH)) else "rule_based_fallback"

    return BatchEnrichResult(
        enriched_count=len(updated),
        model_status=model_status,
        sample_predictions=sample,
    )
