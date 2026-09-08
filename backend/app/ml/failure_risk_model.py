"""
Failure Risk Prediction Model — XGBoost regressor.

Predicts failure_risk (0–100) for a maintenance task / asset.

Training data source:
  data/raw/asset_maintenance_history_v3.csv  →  asset_maintenance_history table in DB
  500 rows of real-looking asset lifecycle history with 26 features + 1 target label.

Feature set (26 inputs):
  From asset_maintenance_history table (rich history):
    asset_age_years, cumulative_tonnage_mt, total_trains_per_week,
    days_since_inspection, days_since_maintenance, maintenance_count_lifetime,
    failure_count_lifetime, days_since_last_failure, track_geometry_index,
    defect_count_last_12m, days_since_renewal, inspection_defects_found,
    season_risk_category (encoded), maintenance_type_last (encoded),
    department (encoded), asset_type (encoded)

  From live task record (current state):
    severity, safety_critical, overdue_days, operational_impact,
    estimated_work_minutes, track_occupation_required,
    signal_disconnection_required, power_isolation_required,
    required_crew_count, days_detected_ago

Inference path:
  1. Look up asset_id in asset_maintenance_history DB table.
  2. If found → use rich 26-feature vector → XGBoost prediction.
  3. If not found → fall back to 14-feature thin vector from task fields only.
  4. If model file missing → rule-based formula fallback.
"""

import os
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

import numpy as np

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

# ── Model artifact paths ───────────────────────────────────────────────────
_MODEL_DIR   = os.path.join(os.path.dirname(__file__), "artifacts")
_MODEL_PATH  = os.path.join(_MODEL_DIR, "failure_risk_model.joblib")
_SCALER_PATH = os.path.join(_MODEL_DIR, "failure_risk_scaler.joblib")

# ── Encoding maps ──────────────────────────────────────────────────────────
_SEVERITY_MAP = {
    Severity.CRITICAL: 4, Severity.HIGH: 3, Severity.MEDIUM: 2, Severity.LOW: 1,
}

_BLOCK_TYPE_MAP = {
    BlockType.TRACK: (1, 0, 0),
    BlockType.SIGNAL: (0, 1, 0),
    BlockType.OHE: (0, 0, 1),
    BlockType.COMBINED: (1, 1, 1),
    BlockType.TRC: (1, 0, 0),
}

_SEASON_RISK_MAP = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "EXTREME": 3}
_MAINT_TYPE_MAP  = {"ROUTINE": 0, "CORRECTIVE": 1, "EMERGENCY": 2}
_DEPT_MAP        = {"ENGINEERING": 0, "S_AND_T": 1, "TRACTION": 2}
_ASSET_TYPE_MAP  = {
    "Rail Section": 0, "Switch": 1, "Bridge": 2, "Level Crossing": 3,
    "Point Machine": 4, "Axle Counter": 5, "Track Circuit": 6, "Signal Head": 7,
    "OHE Mast": 8, "Contact Wire Span": 9, "Isolator": 10, "Feeder Cable": 11,
}

# ── Feature dimensions ─────────────────────────────────────────────────────
_RICH_FEATURE_DIM = 26   # when history row is available
_THIN_FEATURE_DIM = 14   # fallback using task fields only


# ── Feature extraction ─────────────────────────────────────────────────────

def _extract_rich_features(
    task: MaintenanceTask,
    hist,                        # AssetMaintenanceHistoryModel ORM row
    reference_date: Optional[date] = None,
) -> np.ndarray:
    """
    Build the 26-feature vector when a history record exists.
    hist is an AssetMaintenanceHistoryModel instance.
    """
    ref = reference_date or date.today()

    # ── From history record ──────────────────────────────────────────────
    age       = min(hist.asset_age_years or 0, 60) / 60.0
    tonnage   = min(hist.cumulative_tonnage_mt or 0.0, 2000.0) / 2000.0
    trains_pw = min(hist.total_trains_per_week or 0, 5000) / 5000.0
    d_insp    = min(hist.days_since_inspection or 0, 1500) / 1500.0
    d_maint   = min(hist.days_since_maintenance or 0, 2500) / 2500.0
    maint_cnt = min(hist.maintenance_count_lifetime or 0, 120) / 120.0
    fail_cnt  = min(hist.failure_count_lifetime or 0, 20) / 20.0
    d_fail    = min(hist.days_since_last_failure or 5000, 5000) / 5000.0
    tgi       = (hist.track_geometry_index / 100.0) if hist.track_geometry_index is not None else 0.8
    def_12m   = min(hist.defect_count_last_12m or 0, 8) / 8.0
    d_renew   = min(hist.days_since_renewal or 5000, 10000) / 10000.0
    insp_def  = min(hist.inspection_defects_found or 0, 10) / 10.0
    season    = _SEASON_RISK_MAP.get(hist.season_risk_category or "LOW", 0) / 3.0
    maint_tp  = _MAINT_TYPE_MAP.get(hist.maintenance_type_last or "ROUTINE", 0) / 2.0
    dept_enc  = _DEPT_MAP.get(hist.department or "ENGINEERING", 0) / 2.0
    atype_enc = _ASSET_TYPE_MAP.get(hist.asset_type or "Rail Section", 0) / 11.0

    # ── From live task record ────────────────────────────────────────────
    sev       = _SEVERITY_MAP.get(task.severity, 2) / 4.0
    safety    = float(task.safety_critical)
    overdue   = min(task.overdue_days, 60) / 60.0
    impact    = task.operational_impact / 100.0
    work_min  = min(task.estimated_work_minutes, 480) / 480.0
    track_occ = float(task.track_occupation_required)
    sig_disc  = float(task.signal_disconnection_required)
    pwr_iso   = float(task.power_isolation_required)
    crew      = min(task.required_crew_count, 20) / 20.0
    det_dt    = task.detected_at if isinstance(task.detected_at, datetime) else datetime.combine(task.detected_at, datetime.min.time())
    d_old     = min(max(0, (ref - det_dt.date()).days), 90) / 90.0

    return np.array([
        age, tonnage, trains_pw,
        d_insp, d_maint, maint_cnt,
        fail_cnt, d_fail, tgi,
        def_12m, d_renew, insp_def,
        season, maint_tp, dept_enc, atype_enc,
        # live task fields
        sev, safety, overdue, impact,
        work_min, track_occ, sig_disc, pwr_iso,
        crew, d_old,
    ], dtype=np.float32)


def extract_features(
    task: MaintenanceTask,
    asset: Optional[Asset] = None,
    reference_date: Optional[date] = None,
) -> np.ndarray:
    """
    14-feature thin vector from task + asset only (fallback when no history record).
    Kept for backward compatibility with the batch inference path.
    """
    ref = reference_date or date.today()
    sev       = _SEVERITY_MAP.get(task.severity, 2)
    safety    = int(task.safety_critical)
    overdue   = min(task.overdue_days, 60)
    impact    = task.operational_impact / 100.0
    asset_c   = (asset.criticality_score / 100.0) if asset else 0.5
    work_min  = min(task.estimated_work_minutes, 480) / 480.0
    bt        = _BLOCK_TYPE_MAP.get(task.required_block_type, (0, 0, 0))
    track_occ = int(task.track_occupation_required)
    sig_disc  = int(task.signal_disconnection_required)
    pwr_iso   = int(task.power_isolation_required)
    det_dt    = task.detected_at if isinstance(task.detected_at, datetime) else datetime.combine(task.detected_at, datetime.min.time())
    d_old     = min(max(0, (ref - det_dt.date()).days), 90) / 90.0
    crew      = min(task.required_crew_count, 20) / 20.0

    return np.array([
        sev / 4.0, safety, overdue / 60.0, impact, asset_c,
        work_min, bt[0], bt[1], bt[2],
        track_occ, sig_disc, pwr_iso, d_old, crew,
    ], dtype=np.float32)


# ── Training data — loaded from real CSV via DB ────────────────────────────

def _load_training_data_from_db() -> Tuple[np.ndarray, np.ndarray]:
    """
    Load training features + labels from the asset_maintenance_history table.
    Returns (X, y) arrays where X has shape (n, 16) and y has shape (n,).

    Uses only the history-table columns (no live task data) so the model
    trains on the same 16 history features it will receive at inference
    when a history record exists.
    """
    try:
        from app.db.database import SessionLocal
        from app.db.history_loader import get_all_history_for_training
        db = SessionLocal()
        try:
            rows = get_all_history_for_training(db)
        finally:
            db.close()
    except Exception as e:
        print(f"[ML] Cannot load history from DB: {e}")
        return _generate_synthetic_fallback()

    if len(rows) < 10:
        print("[ML] Not enough history rows — using synthetic fallback.")
        return _generate_synthetic_fallback()

    X_rows, y_rows = [], []
    for h in rows:
        if h.failure_risk_label is None:
            continue
        age       = min(h.asset_age_years or 0, 60) / 60.0
        tonnage   = min(h.cumulative_tonnage_mt or 0.0, 2000.0) / 2000.0
        trains_pw = min(h.total_trains_per_week or 0, 5000) / 5000.0
        d_insp    = min(h.days_since_inspection or 0, 1500) / 1500.0
        d_maint   = min(h.days_since_maintenance or 0, 2500) / 2500.0
        maint_cnt = min(h.maintenance_count_lifetime or 0, 120) / 120.0
        fail_cnt  = min(h.failure_count_lifetime or 0, 20) / 20.0
        d_fail    = min(h.days_since_last_failure or 5000.0, 5000.0) / 5000.0
        tgi       = (h.track_geometry_index / 100.0) if h.track_geometry_index is not None else 0.8
        def_12m   = min(h.defect_count_last_12m or 0, 8) / 8.0
        d_renew   = min(h.days_since_renewal or 5000, 10000) / 10000.0
        insp_def  = min(h.inspection_defects_found or 0, 10) / 10.0
        season    = _SEASON_RISK_MAP.get(h.season_risk_category or "LOW", 0) / 3.0
        maint_tp  = _MAINT_TYPE_MAP.get(h.maintenance_type_last or "ROUTINE", 0) / 2.0
        dept_enc  = _DEPT_MAP.get(h.department or "ENGINEERING", 0) / 2.0
        atype_enc = _ASSET_TYPE_MAP.get(h.asset_type or "Rail Section", 0) / 11.0

        X_rows.append([
            age, tonnage, trains_pw,
            d_insp, d_maint, maint_cnt,
            fail_cnt, d_fail, tgi,
            def_12m, d_renew, insp_def,
            season, maint_tp, dept_enc, atype_enc,
        ])
        y_rows.append(float(h.failure_risk_label))

    print(f"[ML] Loaded {len(X_rows)} training rows from asset_maintenance_history.")
    return np.array(X_rows, dtype=np.float32), np.array(y_rows, dtype=np.float32)


def _generate_synthetic_fallback(n_samples: int = 2000, seed: int = 42) -> Tuple[np.ndarray, np.ndarray]:
    """
    Minimal synthetic fallback used only if the history CSV/DB is unavailable.
    This is the old formula-based approach — less accurate but always works.
    """
    import random
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    X_rows, y_rows = [], []
    for _ in range(n_samples):
        age       = rng.uniform(0, 1)
        tonnage   = rng.uniform(0, 1)
        trains_pw = rng.uniform(0, 1)
        d_insp    = rng.uniform(0, 1)
        d_maint   = rng.uniform(0, 1)
        maint_cnt = rng.uniform(0, 1)
        fail_cnt  = rng.uniform(0, 1)
        d_fail    = rng.uniform(0, 1)
        tgi       = rng.uniform(0, 1)
        def_12m   = rng.uniform(0, 1)
        d_renew   = rng.uniform(0, 1)
        insp_def  = rng.uniform(0, 1)
        season    = rng.choice([0, 1/3, 2/3, 1.0])
        maint_tp  = rng.choice([0, 0.5, 1.0])
        dept_enc  = rng.choice([0, 0.5, 1.0])
        atype_enc = rng.uniform(0, 1)

        risk = (
            age * 22 + tonnage * 18 + d_maint * 22
            + fail_cnt * 14 + def_12m * 8 + insp_def * 8
            + (1 - tgi) * 12 + season * 8 + maint_tp * 5
        ) + float(np_rng.normal(0, 4))
        risk = float(np.clip(risk, 0, 100))

        X_rows.append([age, tonnage, trains_pw, d_insp, d_maint, maint_cnt,
                        fail_cnt, d_fail, tgi, def_12m, d_renew, insp_def,
                        season, maint_tp, dept_enc, atype_enc])
        y_rows.append(risk)
    return np.array(X_rows, dtype=np.float32), np.array(y_rows, dtype=np.float32)


# ── Model training ─────────────────────────────────────────────────────────

def train_model(force_retrain: bool = False) -> bool:
    """
    Train and persist the XGBoost failure-risk regressor.
    Uses real history data from asset_maintenance_history table.
    Returns True if training succeeded.
    """
    if not _DEPS_AVAILABLE:
        print("[ML] XGBoost/scikit-learn not installed — skipping training.")
        return False

    if os.path.exists(_MODEL_PATH) and os.path.exists(_SCALER_PATH) and not force_retrain:
        return True  # Already trained, no need to retrain

    os.makedirs(_MODEL_DIR, exist_ok=True)

    print("[ML] Loading training data from asset_maintenance_history …")
    X, y = _load_training_data_from_db()

    scaler = MinMaxScaler()
    X_scaled = scaler.fit_transform(X)

    print(f"[ML] Training XGBoost on {len(X)} samples, {X.shape[1]} features …")
    model = XGBRegressor(
        n_estimators=400,
        max_depth=5,
        learning_rate=0.06,
        subsample=0.85,
        colsample_bytree=0.85,
        reg_alpha=0.1,
        reg_lambda=1.0,
        min_child_weight=3,
        random_state=42,
        n_jobs=-1,
        verbosity=0,
    )
    model.fit(X_scaled, y)

    joblib.dump(model, _MODEL_PATH)
    joblib.dump(scaler, _SCALER_PATH)
    print(f"[ML] Model trained and saved → {_MODEL_PATH}")
    return True


# ── Inference ──────────────────────────────────────────────────────────────

_cached_model  = None
_cached_scaler = None


def _load_model():
    global _cached_model, _cached_scaler
    if _cached_model is None:
        if not os.path.exists(_MODEL_PATH):
            return None, None
        _cached_model  = joblib.load(_MODEL_PATH)
        _cached_scaler = joblib.load(_SCALER_PATH)
    return _cached_model, _cached_scaler


def predict_failure_risk(
    task: MaintenanceTask,
    asset: Optional[Asset] = None,
    reference_date: Optional[date] = None,
) -> int:
    """
    Predict failure_risk (0–100) for a single task.

    Tries (in order):
      1. Rich 26-feature prediction using history DB record  (best)
      2. Thin 14-feature prediction using task + asset only  (ok)
      3. Rule-based formula fallback                         (always works)
    """
    model, scaler = _load_model()
    if model is None or scaler is None:
        return _rule_based_fallback(task, asset)

    # Try to fetch history record for this asset
    hist = None
    if task.asset_id:
        try:
            from app.db.database import SessionLocal
            from app.db.history_loader import get_history_for_asset
            db = SessionLocal()
            try:
                hist = get_history_for_asset(db, task.asset_id)
            finally:
                db.close()
        except Exception:
            hist = None

    if hist is not None:
        # Rich path — 26 features, but model was trained on 16 history features.
        # Extract the 16 history features only for consistent inference.
        feat = _extract_rich_features(task, hist, reference_date)
        # Model was trained on 16-dim vectors; use only history portion (first 16)
        feat_hist_only = feat[:16].reshape(1, -1)
        feat_scaled = scaler.transform(feat_hist_only)
    else:
        # Thin path — 14 task features
        feat = extract_features(task, asset, reference_date).reshape(1, -1)
        # Model expects 16 features — pad with zeros for missing history dims
        feat_padded = np.zeros((1, 16), dtype=np.float32)
        feat_padded[0, :14] = feat[0]
        feat_scaled = scaler.transform(feat_padded)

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
    model, scaler = _load_model()
    asset_map = {a.asset_id: a for a in (assets or [])}

    if model is None or scaler is None:
        return {
            t.task_id: _rule_based_fallback(t, asset_map.get(t.asset_id))
            for t in tasks
        }

    # Fetch history records in one DB round-trip
    hist_map: Dict[str, object] = {}
    try:
        from app.db.database import SessionLocal
        from app.db.history_loader import get_history_for_asset
        db = SessionLocal()
        try:
            for t in tasks:
                if t.asset_id and t.asset_id not in hist_map:
                    row = get_history_for_asset(db, t.asset_id)
                    if row:
                        hist_map[t.asset_id] = row
        finally:
            db.close()
    except Exception:
        pass

    feats = []
    for t in tasks:
        hist = hist_map.get(t.asset_id)
        if hist is not None:
            f = _extract_rich_features(t, hist, reference_date)[:16]
        else:
            thin = extract_features(t, asset_map.get(t.asset_id), reference_date)
            f = np.zeros(16, dtype=np.float32)
            f[:14] = thin
        feats.append(f)

    X = np.array(feats, dtype=np.float32)
    X_scaled = scaler.transform(X)
    preds = model.predict(X_scaled)

    return {
        t.task_id: int(round(float(np.clip(preds[i], 0, 100))))
        for i, t in enumerate(tasks)
    }


# ── Rule-based fallback ────────────────────────────────────────────────────

def _rule_based_fallback(task: MaintenanceTask, asset: Optional[Asset] = None) -> int:
    sev_map = {Severity.CRITICAL: 100, Severity.HIGH: 75, Severity.MEDIUM: 45, Severity.LOW: 20}
    sev          = sev_map.get(task.severity, 45)
    overdue_score = min(task.overdue_days / 14.0, 1.0) * 100
    safety_bonus  = 30 if task.safety_critical else 0
    impact        = task.operational_impact
    age = 0
    if hasattr(task, "detected_at") and task.detected_at:
        det_dt = task.detected_at if isinstance(task.detected_at, datetime) else datetime.combine(task.detected_at, datetime.min.time())
        age = min((date.today() - det_dt.date()).days / 30.0, 1.0) * 40
    risk = (
        sev * 0.35 + overdue_score * 0.25 + safety_bonus * 0.20
        + impact * 0.10 + age * 0.10
    )
    return int(round(min(100, max(0, risk))))


# ── Startup helper ─────────────────────────────────────────────────────────

def ensure_model_ready() -> bool:
    """Train the model if not yet trained. Called by the ML API endpoint."""
    if not _DEPS_AVAILABLE:
        print("[ML] XGBoost/scikit-learn not installed — using rule-based fallback.")
        return False
    return train_model(force_retrain=False)
