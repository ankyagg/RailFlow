"""
Train Conflict Cost Engine — Phase 5.

Computes a numeric disruption cost when a maintenance possession window
overlaps or is close to scheduled train movements. Higher-priority trains
(Rajdhani, Shatabdi) produce higher conflict costs.

The cost feeds into the CP-SAT objective so the solver prefers windows
that disrupt fewer and less important services.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from app.schemas.train import Train, TrainMovement

# ---------------------------------------------------------------------------
# Train priority class → disruption weight
# Each train has a priority_weight field (0–10). We map class names as
# a fallback when Train metadata isn't available.
# ---------------------------------------------------------------------------
DEFAULT_PRIORITY_WEIGHTS: Dict[str, float] = {
    "HIGHEST": 10.0,   # Rajdhani, Vande Bharat, Duronto
    "HIGH":     7.0,   # Shatabdi, Superfast, Mail/Express
    "MEDIUM":   4.0,   # Passenger, MEMU
    "LOW":      2.0,   # Goods / Freight
    "LOWEST":   1.0,   # Ballast, Departmental
}

# Buffer before/after a train where we still incur a "proximity" penalty
# (lower cost than direct overlap)
PROXIMITY_BUFFER_MINUTES = 15
PROXIMITY_PENALTY_FACTOR = 0.3  # 30% of overlap cost

# ---------------------------------------------------------------------------
# Window admissibility policy (BR-02)
#
# A possession that *directly overlaps* a train movement means that train must
# be regulated (held, diverted or short-terminated). That is a real operating
# decision, not a free cost, so it is bounded rather than merely penalised:
#   - premium services are never regulated for planned maintenance;
#   - a single possession may not regulate an unbounded number of services.
# Windows breaching either rule are marked INVALID and never reach the solver.
# ---------------------------------------------------------------------------
NEVER_REGULATE_AT_OR_ABOVE_WEIGHT = 10.0  # Rajdhani / Vande Bharat / Duronto
MAX_TRAINS_REGULATED = 6                  # Ceiling per possession


def _overlap_minutes(
    a_start: datetime, a_end: datetime,
    b_start: datetime, b_end: datetime,
) -> float:
    """Return the number of overlapping minutes between two intervals."""
    overlap_start = max(a_start, b_start)
    overlap_end = min(a_end, b_end)
    if overlap_start >= overlap_end:
        return 0.0
    return (overlap_end - overlap_start).total_seconds() / 60.0


def compute_single_train_conflict(
    window_start: datetime,
    window_end: datetime,
    movement: TrainMovement,
    train_lookup: Optional[Dict[str, Train]] = None,
) -> Tuple[float, dict]:
    """
    Compute conflict cost between a candidate window and a single train movement.

    If a train_lookup is provided, gets priority_weight from Train metadata.
    Otherwise falls back to default weight of 4.0 (medium priority).

    Returns:
        (cost, details) where details has overlap_minutes, proximity_minutes, etc.
    """
    train_start = movement.entry_time
    train_end = movement.exit_time

    # Look up the train for its priority
    weight = 4.0  # Default: MEDIUM
    priority_class = "MEDIUM"
    train_name = movement.train_id
    train_number = movement.train_id

    if train_lookup and movement.train_id in train_lookup:
        train_meta = train_lookup[movement.train_id]
        weight = train_meta.priority_weight
        priority_class = train_meta.priority_class
        train_name = train_meta.train_name
        train_number = train_meta.train_no

    # Direct overlap
    direct = _overlap_minutes(window_start, window_end, train_start, train_end)
    direct_cost = direct * weight

    # Proximity penalty (buffer zone before/after train)
    buf = timedelta(minutes=PROXIMITY_BUFFER_MINUTES)
    buffered_start = train_start - buf
    buffered_end = train_end + buf

    proximity_before = _overlap_minutes(window_start, window_end, buffered_start, train_start)
    proximity_after = _overlap_minutes(window_start, window_end, train_end, buffered_end)
    proximity_total = proximity_before + proximity_after
    proximity_cost = proximity_total * weight * PROXIMITY_PENALTY_FACTOR

    total = round(direct_cost + proximity_cost, 2)

    details = {
        "train_id": movement.train_id,
        "train_number": train_number,
        "train_name": train_name,
        "priority_class": priority_class,
        "priority_weight": weight,
        "direct_overlap_minutes": round(direct, 1),
        "proximity_minutes": round(proximity_total, 1),
        "cost": total,
    }

    return total, details


def compute_train_conflict_cost(
    window_start: datetime,
    window_end: datetime,
    corridor_id: str,
    train_movements: List[TrainMovement],
    train_lookup: Optional[Dict[str, Train]] = None,
    movements_by_corridor: Optional[Dict[str, List[TrainMovement]]] = None,
) -> Tuple[float, List[dict]]:
    """
    Compute the total train-conflict cost for a candidate window.

    Sums the disruption cost across all train movements on the same corridor
    that overlap or are proximate to the window.
    """
    total_cost = 0.0
    conflict_details: List[dict] = []

    target_movements = (
        movements_by_corridor.get(corridor_id, [])
        if movements_by_corridor is not None
        else [m for m in train_movements if m.corridor_id == corridor_id]
    )

    w_date = window_start.date()
    date_filtered_movements = [
        m for m in target_movements
        if (m.service_date and abs((m.service_date - w_date).days) <= 1)
        or (abs((m.entry_time.date() - w_date).days) <= 1)
    ]

    for m in date_filtered_movements:
        cost, details = compute_single_train_conflict(window_start, window_end, m, train_lookup)
        if cost > 0:
            total_cost += cost
            conflict_details.append(details)

    return round(total_cost, 2), conflict_details


def summarize_window_regulation(
    window_start: datetime,
    window_end: datetime,
    corridor_id: str,
    train_movements: List[TrainMovement],
    train_lookup: Optional[Dict[str, Train]] = None,
    movements_by_corridor: Optional[Dict[str, List[TrainMovement]]] = None,
) -> dict:
    """
    Classify the operational impact of taking possession over a window.
    """
    regulated: List[dict] = []
    proximate = 0
    total_cost = 0.0

    target_movements = (
        movements_by_corridor.get(corridor_id, [])
        if movements_by_corridor is not None
        else [m for m in train_movements if m.corridor_id == corridor_id]
    )

    # Date-bound pre-filter: only check movements within 1 day of window date
    w_date = window_start.date()
    date_filtered_movements = [
        m for m in target_movements
        if (m.service_date and abs((m.service_date - w_date).days) <= 1)
        or (abs((m.entry_time.date() - w_date).days) <= 1)
    ]

    for m in date_filtered_movements:
        cost, details = compute_single_train_conflict(window_start, window_end, m, train_lookup)
        if cost <= 0:
            continue

        total_cost += cost
        if details["direct_overlap_minutes"] > 0:
            regulated.append(details)
        else:
            proximate += 1

    max_weight = max((d["priority_weight"] for d in regulated), default=0.0)

    admissible = True
    reason = ""
    if max_weight >= NEVER_REGULATE_AT_OR_ABOVE_WEIGHT:
        premium = next(d for d in regulated if d["priority_weight"] >= NEVER_REGULATE_AT_OR_ABOVE_WEIGHT)
        admissible = False
        reason = (
            f"Would regulate premium service {premium['train_number']} "
            f"({premium['priority_class']}) — not permitted for planned maintenance"
        )
    elif len(regulated) > MAX_TRAINS_REGULATED:
        admissible = False
        reason = (
            f"Would regulate {len(regulated)} services "
            f"(operating ceiling is {MAX_TRAINS_REGULATED})"
        )

    return {
        "cost": round(total_cost, 2),
        "trains_regulated": regulated,
        "trains_proximate": proximate,
        "max_priority_weight": max_weight,
        "admissible": admissible,
        "rejection_reason": reason,
    }
