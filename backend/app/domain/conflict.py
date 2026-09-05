"""
Train Conflict Cost Engine — Phase 5 + TAL (Traffic on Adjacent Line).

Computes a numeric disruption cost when a maintenance possession window
overlaps or is close to scheduled train movements. Higher-priority trains
(Rajdhani, Shatabdi) produce higher conflict costs.

The cost feeds into the CP-SAT objective so the solver prefers windows
that disrupt fewer and less important services.

TAL (Traffic on Adjacent Line) — Multi-Track Corridors
-------------------------------------------------------
When number_of_tracks >= 2, a possession on one track does NOT stop trains.
Traffic is diverted to the adjacent running line via crossover switches.
Consequences:
  - Direct conflict cost is scaled by TAL_RESIDUAL_COST_FACTOR (~15%) to
    account for speed restrictions through crossovers only.
  - Premium trains (Rajdhani, Vande Bharat) are still allowed — they run
    on the free adjacent line at reduced speed.
  - The NEVER_REGULATE and MAX_TRAINS_REGULATED rules are relaxed since
    no service is actually stopped.
  - The window remains ADMISSIBLE unless all alternate tracks are already
    occupied by other possessions (handled by solver Constraint C-6).
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from app.schemas.train import Train, TrainMovement

# ---------------------------------------------------------------------------
# Train priority class → disruption weight
# ---------------------------------------------------------------------------
DEFAULT_PRIORITY_WEIGHTS: Dict[str, float] = {
    "HIGHEST": 10.0,   # Rajdhani, Vande Bharat, Duronto
    "HIGH":     7.0,   # Shatabdi, Superfast, Mail/Express
    "MEDIUM":   4.0,   # Passenger, MEMU
    "LOW":      2.0,   # Goods / Freight
    "LOWEST":   1.0,   # Ballast, Departmental
}

# Buffer before/after a train where we still incur a "proximity" penalty
PROXIMITY_BUFFER_MINUTES = 15
PROXIMITY_PENALTY_FACTOR = 0.3  # 30% of overlap cost

# ---------------------------------------------------------------------------
# Window admissibility policy (BR-02) — Single-track corridors only
#
# On a single-track corridor, a possession means the line is fully closed.
# Premium services cannot be stopped for planned maintenance.
# On multi-track corridors these rules are relaxed (TAL applies).
# ---------------------------------------------------------------------------
NEVER_REGULATE_AT_OR_ABOVE_WEIGHT = 10.0   # Rajdhani / Vande Bharat / Duronto
MAX_TRAINS_REGULATED = 6                   # Ceiling per possession (single-track)

# ---------------------------------------------------------------------------
# TAL (Traffic on Adjacent Line) constants — Multi-track corridors
#
# When a track is blocked, trains shift to the adjacent line through crossover
# switches. The only real cost is the crossover speed restriction delay.
# TAL_RESIDUAL_COST_FACTOR: fraction of normal conflict cost retained.
# ---------------------------------------------------------------------------
TAL_RESIDUAL_COST_FACTOR = 0.15    # 15% residual cost (crossover delay only)
TAL_MAX_TRAINS_SHIFTED = 999       # Effectively unlimited — trains just cross over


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
    number_of_tracks: int = 1,
) -> Tuple[float, dict]:
    """
    Compute conflict cost between a candidate window and a single train movement.

    On multi-track corridors (number_of_tracks >= 2) TAL applies:
    trains shift to an adjacent line so cost is reduced to TAL_RESIDUAL_COST_FACTOR
    of the normal cost — reflecting crossover speed-restriction delay only.

    Returns:
        (cost, details) where details includes overlap_minutes, proximity_minutes,
        tal_applicable flag, etc.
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

    tal_applicable = number_of_tracks >= 2

    # Direct overlap cost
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

    raw_cost = direct_cost + proximity_cost

    # TAL reduction: trains divert to adjacent track — only crossover delay remains
    if tal_applicable:
        total = round(raw_cost * TAL_RESIDUAL_COST_FACTOR, 2)
    else:
        total = round(raw_cost, 2)

    details = {
        "train_id": movement.train_id,
        "train_number": train_number,
        "train_name": train_name,
        "priority_class": priority_class,
        "priority_weight": weight,
        "direct_overlap_minutes": round(direct, 1),
        "proximity_minutes": round(proximity_total, 1),
        "tal_applicable": tal_applicable,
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
    number_of_tracks: int = 1,
) -> Tuple[float, List[dict]]:
    """
    Compute the total train-conflict cost for a candidate window.

    Sums the disruption cost across all train movements on the same corridor
    that overlap or are proximate to the window. Applies TAL reduction when
    number_of_tracks >= 2.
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
        cost, details = compute_single_train_conflict(
            window_start, window_end, m, train_lookup, number_of_tracks
        )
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
    number_of_tracks: int = 1,
) -> dict:
    """
    Classify the operational impact of taking possession over a window.

    On single-track corridors, regulated trains are actually stopped.
    On multi-track corridors (TAL), trains shift to adjacent lines —
    the window is admissible even with premium services running, as long
    as the solver's C-6 constraint (max simultaneous possessions ≤ tracks)
    is respected at solve time.
    """
    tal_applicable = number_of_tracks >= 2

    regulated: List[dict] = []    # trains with direct overlap (would be stopped on single-track)
    shifted: List[dict] = []      # same trains, but TAL means they just cross over
    proximate: List[dict] = []
    total_cost = 0.0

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
        cost, details = compute_single_train_conflict(
            window_start, window_end, m, train_lookup, number_of_tracks
        )
        if cost <= 0:
            continue

        total_cost += cost
        if details["direct_overlap_minutes"] > 0:
            if tal_applicable:
                shifted.append(details)      # TAL: shifted to adjacent track
            else:
                regulated.append(details)    # Single-track: actually stopped
        else:
            proximate.append(details)

    # For admissibility policy, use shifted list on multi-track, regulated on single-track
    affected = shifted if tal_applicable else regulated
    max_weight = max((d["priority_weight"] for d in affected), default=0.0)

    admissible = True
    reason = ""

    if tal_applicable:
        # Multi-track: TAL applies — window is always admissible here.
        # The solver's C-6 constraint (sum of used windows ≤ number_of_tracks)
        # enforces that we don't exceed available tracks at solve time.
        # No premium-train veto, no regulated-count ceiling.
        pass
    else:
        # Single-track: strict admissibility policy
        if max_weight >= NEVER_REGULATE_AT_OR_ABOVE_WEIGHT:
            premium = next(d for d in regulated if d["priority_weight"] >= NEVER_REGULATE_AT_OR_ABOVE_WEIGHT)
            admissible = False
            reason = (
                f"Would regulate premium service {premium['train_number']} "
                f"({premium['priority_class']}) — not permitted for planned maintenance "
                f"on single-track corridor"
            )
        elif len(regulated) > MAX_TRAINS_REGULATED:
            admissible = False
            reason = (
                f"Would regulate {len(regulated)} services "
                f"(operating ceiling is {MAX_TRAINS_REGULATED} on single-track)"
            )

    return {
        "cost": round(total_cost, 2),
        "trains_regulated": regulated,      # actually stopped (single-track only)
        "trains_shifted": shifted,          # diverted via TAL (multi-track)
        "trains_proximate": len(proximate),
        "trains_proximate_details": proximate,
        "max_priority_weight": max_weight,
        "admissible": admissible,
        "rejection_reason": reason,
        "tal_applicable": tal_applicable,
        "number_of_tracks": number_of_tracks,
    }
