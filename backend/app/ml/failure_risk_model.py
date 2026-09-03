"""
Failure Risk Prediction Model — Phase 14 ML Implementation.

Uses an XGBoost regressor to predict failure_risk (0–100) for maintenance tasks.
Trained on synthetic features derived from the existing task/asset corpus,
then applied automatically on every task generation cycle.

Feature engineering:
  - severity_encoded        : CRITICAL=4, HIGH=3, MEDIUM=2, LOW=1
  - safety_critical         : 0/1
  - overdue_days            : continuous
  - operational_impact      : 0-100
  - asset_criticality       : 0-100 (from asset, default 50)
  - estimated_work_minutes  : work scope proxy
  - is_track_task           : block_type == TRACK
  - is_signal_task          : block_type == SIGNAL
  - is_ohe_task             : block_type == OHE
  - track_occupation_req    : 0/1
  - signal_disconnection_req: 0/1
  - power_isolation_req     : 0/1
  - days_detected_ago       : how old is the defect
  - crew_count              : resource demand indicator

Target:
  failure_risk (0–100): probability-scaled estimate that the asset will
  experience a service-affecting failure within the planning horizon
  if this task is not executed.
"""

import hashlib
import os
import random
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np

# Lazy-load heavy dependencies so the module can be imported before install
try:
    import joblib
    from sklearn.preprocessing import MinMaxScaler
    from xgboost import XGBRegressor
    _DEPS_AVAILABLE = True
except ImportError:
    _DEPS_AVAILABLE = False

from app.schemas.asset import Asset
from app.schemas.enums import BlockType, Department, Severity
from app.schemas.task import MaintenanceTask

# ---------------------------------------------------------------------------
# Model artifact path (persisted alongside the module)
# ---------------------------------------------------------------------------
_MODEL_DIR = os.path.join(os.path.dirname(__file__), "artifacts")
_MODEL_PATH = os.path.join(_MODEL_DIR, "failure_risk_model.joblib")
_SCALER_PATH = os.path.join(_MODEL_DIR, "failure_risk_scaler.joblib")

# ---------------------------------------------------------------------------
# Severity → numeric encoding
# ---------------------------------------------------------------------------
_SEVERITY_MAP = {
    Severity.CRITICAL: 4,
    Severity.HIGH: 3,
    Severity.MEDIUM: 2,
    Severity.LOW: 1,
}

_BLOCK_TYPE_MAP = {
    BlockType.TRACK: (1, 0, 0),
    BlockType.SIGNAL: (0, 1, 0),
    BlockType.OHE: (0, 0, 1),
    BlockType.COMBINED: (1, 1, 1),
}


# ---------------------------------------------------------------------------
# Feature Extraction
# ---------------------------------------------------------------------------
def extract_features(
    task: MaintenanceTask,
    asset: Optional[Asset] = None,
    reference_date: Optional[date] = None,
) -> np.ndarray:
    """
    Convert a MaintenanceTask into a numeric feature vector.
    Shape: (14,)
    """
    ref = reference_date or date.today()
    sev = _SEVERITY_MAP.get(task.severity, 2)
    safety = int(task.safety_critical)
    overdue = min(task.overdue_days, 60)
    impact = task.operational_impact / 100.0
    asset_crit = (asset.criticality_score / 100.0) if asset else 0.5
    work_min = min(task.estimated_work_minutes, 480) / 480.0
    bt = _BLOCK_TYPE_MAP.get(task.required_block_type, (0, 0, 0))
    track_occ = int(task.track_occupation_required)
    sig_disc = int(task.signal_disconnection_required)
    pwr_iso = int(task.power_isolation_required)

    detected_dt = task.detected_at if isinstance(task.detected_at, datetime) else datetime.combine(task.detected_at, datetime.min.time())
    days_old = max(0, (ref - detected_dt.date()).days)
    days_old = min(days_old, 90) / 90.0

    crew_count = min(task.required_crew_count, 20) / 20.0

    return np.array([
        sev / 4.0,
        safety,
        overdue / 60.0,
        impact,
        asset_crit,
        work_min,
        bt[0], bt[1], bt[2],
        track_occ, sig_disc, pwr_iso,
        days_old,
        crew_count,
    ], dtype=np.float32)


# ---------------------------------------------------------------------------
# Synthetic Training Data Generation
# ---------------------------------------------------------------------------
def _generate_training_data(
    n_samples: int = 4000,
    seed: int = 42,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Generate synthetic (feature, target) pairs using domain-accurate rules.

    The true failure_risk is defined by a deterministic formula based on the
    underlying domain logic, then Gaussian noise is added so the model cannot
    trivially memorise the formula — it must generalise.

    Rule-of-thumb used for ground truth:
      risk = clip(
          severity_component × 0.35
        + overdue_component  × 0.25
        + safety_component   × 0.20
        + impact_component   × 0.10
        + age_component      × 0.10
        + noise
      , 0, 100)
    """
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    X_rows, y_rows = [], []

    severity_levels = [1, 2, 3, 4]
    block_types = [BlockType.TRACK, BlockType.SIGNAL, BlockType.OHE, BlockType.COMBINED]
    severity_enums = [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]

    for _ in range(n_samples):
        sev_int = rng.choice(severity_levels)
        sev_enum = severity_enums[sev_int - 1]
        safety = rng.choice([0, 1])
        overdue = rng.randint(0, 60)
        impact = rng.uniform(0, 100)
        asset_crit = rng.uniform(10, 100)
        work_min = rng.randint(15, 480)
        bt_enum = rng.choice(block_types)
        bt = _BLOCK_TYPE_MAP[bt_enum]
        track_occ = int(bt[0])
        sig_disc = int(bt[1])
        pwr_iso = int(bt[2])
        days_old = rng.randint(0, 90)
        crew_count = rng.randint(1, 20)

        # Construct the feature vector
        feat = np.array([
            sev_int / 4.0,
            float(safety),
            overdue / 60.0,
            impact / 100.0,
            asset_crit / 100.0,
            min(work_min, 480) / 480.0,
            float(bt[0]), float(bt[1]), float(bt[2]),
            float(track_occ), float(sig_disc), float(pwr_iso),
            days_old / 90.0,
            crew_count / 20.0,
        ], dtype=np.float32)

        # Ground-truth failure risk formula
        severity_component = (sev_int / 4.0) * 100
        overdue_component = min(overdue / 14.0, 1.0) * 100
        safety_bonus = 30 if safety else 0
        impact_component = impact
        age_component = min(days_old / 30.0, 1.0) * 40

        risk = (
            severity_component * 0.35
            + overdue_component * 0.25
            + safety_bonus * 0.20
            + impact_component * 0.10
            + age_component * 0.10
        )
        risk += float(np_rng.normal(0, 5))  # Gaussian noise for realism
        risk = float(np.clip(risk, 0, 100))

        X_rows.append(feat)
        y_rows.append(risk)

    return np.array(X_rows, dtype=np.float32), np.array(y_rows, dtype=np.float32)


# ---------------------------------------------------------------------------
# Model Training
# ---------------------------------------------------------------------------
def train_model(force_retrain: bool = False) -> bool:
    """
    Train and persist the XGBoost failure-risk regressor.

    Returns True if training succeeded, False if dependencies missing.
    """
    if not _DEPS_AVAILABLE:
        return False

    if os.path.exists(_MODEL_PATH) and os.path.exists(_SCALER_PATH) and not force_retrain:
        return True  # Already trained

    os.makedirs(_MODEL_DIR, exist_ok=True)

    print("[ML] Generating synthetic training corpus …")
    X, y = _generate_training_data(n_samples=5000, seed=42)

    # MinMax scale features to [0, 1] range for better XGBoost performance
    scaler = MinMaxScaler()
    X_scaled = scaler.fit_transform(X)

    print("[ML] Training XGBoost failure-risk regressor …")
    model = XGBRegressor(
        n_estimators=300,
        max_depth=5,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.85,
        reg_alpha=0.1,
        reg_lambda=1.0,
        random_state=42,
        n_jobs=-1,
        verbosity=0,
    )
    model.fit(X_scaled, y)

    joblib.dump(model, _MODEL_PATH)
    joblib.dump(scaler, _SCALER_PATH)
    print(f"[ML] Model saved → {_MODEL_PATH}")
    return True


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------
_cached_model = None
_cached_scaler = None


def _load_model():
    """Load a persisted model, or allow callers to use the rule-based fallback.

    Model training must only be initiated by the explicit ML training endpoint.
    Scheduling, health checks, and field reporting cannot wait for optional ML.
    """
    global _cached_model, _cached_scaler
    if _cached_model is None:
        if not os.path.exists(_MODEL_PATH):
            return None, None
        _cached_model = joblib.load(_MODEL_PATH)
        _cached_scaler = joblib.load(_SCALER_PATH)
    return _cached_model, _cached_scaler


def predict_failure_risk(
    task: MaintenanceTask,
    asset: Optional[Asset] = None,
    reference_date: Optional[date] = None,
) -> int:
    """
    Predict failure_risk (0–100 integer) for a single task.

    Falls back to a deterministic rule-based estimate if XGBoost
    is not available (e.g. dependencies not installed).
    """
    model, scaler = _load_model()

    if model is None or scaler is None:
        # Rule-based fallback
        return _rule_based_fallback(task, asset)

    feat = extract_features(task, asset, reference_date).reshape(1, -1)
    feat_scaled = scaler.transform(feat)
    pred = model.predict(feat_scaled)[0]
    return int(round(float(np.clip(pred, 0, 100))))


def predict_failure_risks_batch(
    tasks: List[MaintenanceTask],
    assets: Optional[List[Asset]] = None,
    reference_date: Optional[date] = None,
) -> Dict[str, int]:
    """
    Batch-predict failure_risk for a list of tasks.
    Returns dict {task_id: failure_risk}.
    """
    asset_map = {a.asset_id: a for a in (assets or [])}
    model, scaler = _load_model()

    if model is None or scaler is None:
        return {t.task_id: _rule_based_fallback(t, asset_map.get(t.asset_id)) for t in tasks}

    feats = np.array(
        [extract_features(t, asset_map.get(t.asset_id), reference_date) for t in tasks],
        dtype=np.float32,
    )
    feats_scaled = scaler.transform(feats)
    preds = model.predict(feats_scaled)
    return {
        t.task_id: int(round(float(np.clip(preds[i], 0, 100))))
        for i, t in enumerate(tasks)
    }


def _rule_based_fallback(task: MaintenanceTask, asset: Optional[Asset] = None) -> int:
    """
    Deterministic rule-based failure risk when ML deps are unavailable.
    Mirrors the formula used for synthetic training targets.
    """
    sev_map = {Severity.CRITICAL: 100, Severity.HIGH: 75, Severity.MEDIUM: 45, Severity.LOW: 20}
    sev = sev_map.get(task.severity, 45)
    overdue_score = min(task.overdue_days / 14.0, 1.0) * 100
    safety_bonus = 30 if task.safety_critical else 0
    impact = task.operational_impact
    asset_crit = asset.criticality_score if asset else 50
    age = 0
    if hasattr(task, "detected_at") and task.detected_at:
        detected_dt = task.detected_at if isinstance(task.detected_at, datetime) else datetime.combine(task.detected_at, datetime.min.time())
        age = min((date.today() - detected_dt.date()).days / 30.0, 1.0) * 40

    risk = (
        sev * 0.35
        + overdue_score * 0.25
        + safety_bonus * 0.20
        + impact * 0.10
        + age * 0.10
    )
    return int(round(min(100, max(0, risk))))


# ---------------------------------------------------------------------------
# Auto-train on module import (non-blocking check)
# ---------------------------------------------------------------------------
def ensure_model_ready() -> bool:
    """Ensure model is trained. Called at app startup."""
    if not _DEPS_AVAILABLE:
        print("[ML] XGBoost/scikit-learn not installed — using rule-based fallback.")
        return False
    return train_model(force_retrain=False)
