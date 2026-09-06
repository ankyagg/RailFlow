"""
Priority Engine — weighted maintenance task scoring.

Computes a 0–100 priority score for each maintenance task using
configurable weights. The score feeds into the CP-SAT objective
so higher-priority tasks are preferentially scheduled.

Default weights (prototype assumptions, not railway policy):
  safety_criticality  : 0.30
  asset_criticality    : 0.25
  urgency              : 0.20
  failure_risk         : 0.15
  operational_impact   : 0.10
"""

from typing import Any, Dict, List, Optional

from app.schemas.asset import Asset
from app.schemas.enums import Severity
from app.schemas.task import MaintenanceTask


# Severity → numeric score mapping
SEVERITY_SCORES: Dict[Severity, int] = {
    Severity.LOW: 20,
    Severity.MEDIUM: 45,
    Severity.HIGH: 75,
    Severity.CRITICAL: 100,
}

# Default weight configuration
DEFAULT_WEIGHTS = {
    "safety_criticality": 0.30,
    "asset_criticality": 0.25,
    "urgency": 0.20,
    "failure_risk": 0.15,
    "operational_impact": 0.10,
}


def _compute_safety_score(task: MaintenanceTask) -> int:
    """Safety criticality score based on severity + safety_critical flag."""
    base = SEVERITY_SCORES[task.severity]
    if task.safety_critical:
        return min(100, base + 25)  # Safety-critical tasks get a boost
    return base


def _compute_urgency_score(task: MaintenanceTask) -> int:
    """Urgency score based on overdue days and severity."""
    if task.overdue_days >= 14:
        return 100
    if task.overdue_days >= 7:
        return 85
    if task.overdue_days >= 3:
        return 65
    if task.overdue_days >= 1:
        return 50
    # Not overdue — use severity as a baseline urgency indicator
    return SEVERITY_SCORES[task.severity] // 2


def compute_priority(
    task: MaintenanceTask,
    asset: Optional[Asset] = None,
    weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Compute priority score for a single maintenance task.

    Returns a dict with:
      - priority_score: float (0–100)
      - factors: dict with individual factor contributions
    """
    w = weights or DEFAULT_WEIGHTS

    safety = _compute_safety_score(task)
    asset_crit = asset.criticality_score if asset else 50  # Default mid-range if asset unknown
    urgency = _compute_urgency_score(task)
    # Use ML-predicted failure_risk if available; fall back to rule-based estimate
    if task.failure_risk is not None:
        failure_risk = task.failure_risk
    else:
        # TRC inspection runs that are overdue are high-risk by definition
        if "Track Recording Car" in task.defect_type or "Ultrasonic Rail" in task.defect_type:
            failure_risk = min(100, 60 + task.overdue_days * 3)
        else:
            sev_base = SEVERITY_SCORES[task.severity]
            overdue_boost = min(task.overdue_days * 3, 30)
            safety_boost = 20 if task.safety_critical else 0
            failure_risk = min(100, sev_base * 0.4 + overdue_boost + safety_boost)
    impact = min(100, max(0, task.operational_impact))

    score = (
        w["safety_criticality"] * safety
        + w["asset_criticality"] * asset_crit
        + w["urgency"] * urgency
        + w["failure_risk"] * failure_risk
        + w["operational_impact"] * impact
    )

    score = round(min(100.0, max(0.0, score)), 2)

    failure_risk_source = "ml_predicted" if task.failure_risk is not None else "rule_estimated"

    return {
        "priority_score": score,
        "failure_risk_source": failure_risk_source,
        "factors": {
            "safety_criticality": {"raw": safety, "weight": w["safety_criticality"], "contribution": round(w["safety_criticality"] * safety, 2)},
            "asset_criticality": {"raw": asset_crit, "weight": w["asset_criticality"], "contribution": round(w["asset_criticality"] * asset_crit, 2)},
            "urgency": {"raw": urgency, "weight": w["urgency"], "contribution": round(w["urgency"] * urgency, 2)},
            "failure_risk": {"raw": failure_risk, "weight": w["failure_risk"], "contribution": round(w["failure_risk"] * failure_risk, 2), "source": failure_risk_source},
            "operational_impact": {"raw": impact, "weight": w["operational_impact"], "contribution": round(w["operational_impact"] * impact, 2)},
        },
    }


def score_all_tasks(
    tasks: List[MaintenanceTask],
    assets: Optional[List[Asset]] = None,
    weights: Optional[Dict[str, float]] = None,
) -> List[MaintenanceTask]:
    """
    Score all tasks and attach priority_score to each.

    Returns tasks sorted by priority_score descending (most critical first).
    """
    asset_map = {}
    if assets:
        asset_map = {a.asset_id: a for a in assets}

    scored: List[MaintenanceTask] = []
    for task in tasks:
        asset = asset_map.get(task.asset_id)
        result = compute_priority(task, asset, weights)
        task_copy = task.model_copy(update={"priority_score": result["priority_score"]})
        scored.append(task_copy)

    scored.sort(key=lambda t: t.priority_score or 0, reverse=True)
    return scored
