"""
Traffic Recovery Service.

Generates structured, human-approved recovery proposals for deferred maintenance tasks
that cannot fit into any safe possession window during the active planning horizon.

RailFlow is decision-support software. It NEVER autonomously delays, diverts,
holds, or cancels railway services. Every operational proposal strictly requires
COA/controller sign-off and is logged with full provenance.
"""

import logging
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from app.domain.availability import compute_candidate_windows
from app.domain.conflict import (
    DEFAULT_PRIORITY_WEIGHTS,
    compute_single_train_conflict,
    summarize_window_regulation,
)
from app.schemas.enums import Severity
from app.schemas.recovery import (
    RecoveryActionStatus,
    RecoveryActionType,
    RecoveryPlan,
    SplitMaintenanceProposal,
    SplitPhase,
    TrafficRecoveryAction,
)
from app.schemas.task import MaintenanceTask
from app.schemas.train import Train, TrainMovement

logger = logging.getLogger(__name__)


def _get_corridor_info(corridor_id: str, store: dict, solver_input: Optional[Any] = None) -> dict:
    """Retrieve corridor dictionary from solver input or data store."""
    corridors = []
    if solver_input and hasattr(solver_input, "corridors") and solver_input.corridors:
        corridors = solver_input.corridors
    elif store and "corridors" in store:
        corridors = store["corridors"]

    for c in corridors:
        if isinstance(c, dict) and c.get("corridor_id") == corridor_id:
            return c
        elif hasattr(c, "corridor_id") and c.corridor_id == corridor_id:
            return c if isinstance(c, dict) else c.__dict__
    return {"corridor_id": corridor_id, "number_of_tracks": 1}


def _get_corridor_tracks(corridor_id: str, store: dict, solver_input: Optional[Any] = None) -> int:
    """Return number of tracks on the corridor."""
    if solver_input and hasattr(solver_input, "corridor_tracks") and solver_input.corridor_tracks:
        if corridor_id in solver_input.corridor_tracks:
            return int(solver_input.corridor_tracks[corridor_id])
    info = _get_corridor_info(corridor_id, store, solver_input)
    return int(info.get("number_of_tracks", 1))


def _naive_datetime(value: Any) -> Optional[datetime]:
    """Parse timetable timestamps for comparable, timezone-neutral impact math."""
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except (TypeError, ValueError):
        return None


def find_next_windows(
    task: MaintenanceTask,
    store: dict,
    corridor_tracks: Optional[Dict[str, int]] = None,
    count: int = 3,
    lookahead_days: int = 14,
    start_offset_days: int = 7,
) -> List[Dict[str, Any]]:
    """
    Search up to 14 days beyond the current horizon for next available windows.
    Reuses compute_candidate_windows and summarize_window_regulation.
    Returns chronologically ordered window dictionaries.
    """
    movements: List[TrainMovement] = store.get("movements", [])
    goods = store.get("goods_forecasts", [])
    trains: List[Train] = store.get("trains", [])
    train_lookup: Dict[str, Train] = {t.train_id: t for t in trains if hasattr(t, "train_id")}

    n_tracks = 1
    if corridor_tracks and task.corridor_id in corridor_tracks:
        n_tracks = corridor_tracks[task.corridor_id]
    else:
        n_tracks = _get_corridor_tracks(task.corridor_id, store)

    total_duration_needed = (
        task.estimated_work_minutes
        + getattr(task, "setup_minutes", 15)
        + getattr(task, "clearance_minutes", 15)
    )

    # Recovery windows must be actionable from the current planning date. The
    # task detection date is historical evidence, not the start of a new search.
    base_date = date.today()
    horizon_start = base_date + timedelta(days=start_offset_days)

    valid_windows: List[Dict[str, Any]] = []

    for d_idx in range(lookahead_days):
        cur_date = horizon_start + timedelta(days=d_idx)
        # Compute candidates on this corridor & date
        candidates = compute_candidate_windows(
            corridor_id=task.corridor_id,
            target_date=cur_date,
            train_movements=movements,
            goods_forecasts=goods,
            min_duration_minutes=total_duration_needed,
            include_operational_shadows=True,
        )

        for cw in candidates:
            # Check duration
            w_start = cw.start_time
            w_end = cw.end_time
            dur = int((w_end - w_start).total_seconds() / 60)
            if dur < total_duration_needed:
                continue

            summary = summarize_window_regulation(
                window_start=w_start,
                window_end=w_end,
                corridor_id=task.corridor_id,
                train_movements=movements,
                train_lookup=train_lookup,
                number_of_tracks=n_tracks,
            )
            window_train_details = []
            for impact in summary.get("trains_regulated", []) + summary.get("trains_shifted", []):
                movement = next((item for item in movements if item.train_id == impact.get("train_id") and item.corridor_id == task.corridor_id), None)
                train = train_lookup.get(impact.get("train_id"))
                window_train_details.append({
                    **impact,
                    "train_no": impact.get("train_number", impact.get("train_id")),
                    "train_name": impact.get("train_name", "Unknown service"),
                    "train_type": getattr(train, "train_type", "Unknown"),
                    "service_date": movement.service_date.isoformat() if movement and hasattr(movement.service_date, "isoformat") else None,
                })

            valid_windows.append({
                "window_id": cw.window_id,
                "corridor_id": task.corridor_id,
                "date": cur_date.isoformat(),
                "start_time": w_start.isoformat(),
                "end_time": w_end.isoformat(),
                "duration_minutes": dur,
                "conflict_cost": summary.get("total_conflict_cost", 0.0),
                "is_admissible": summary.get("admissible", True),
                "affected_train_count": len(summary.get("trains_regulated", [])) + len(summary.get("trains_shifted", [])),
                "affected_train_details": window_train_details,
                "label": getattr(cw, "label", f"Window {cur_date} ({dur}m)"),
            })

        if len(valid_windows) >= count:
            valid_windows.sort(key=lambda w: w["start_time"])
            return valid_windows[:count]

    # Sort chronologically
    valid_windows.sort(key=lambda w: w["start_time"])
    return valid_windows[:count]


def propose_split_maintenance(
    task: MaintenanceTask,
    max_available_window_duration: Optional[int] = None,
) -> Optional[SplitMaintenanceProposal]:
    """
    Propose dividing a maintenance task into sequential phases.
    Only proposed when task work + setup + clearance exceeds allowable window duration.
    Always marks requires_engineering_validation = True.
    Never auto-schedules phases.
    """
    setup = getattr(task, "setup_minutes", 15)
    clearance = getattr(task, "clearance_minutes", 15)
    total_needed = task.estimated_work_minutes + setup + clearance

    # Trigger split if max_available_window is known and total_needed exceeds it,
    # or if total_needed is large (> 180 minutes)
    threshold = max_available_window_duration if max_available_window_duration is not None else 180
    if total_needed <= threshold:
        return None

    # Divide work into conservative, realistic engineering phases
    phases: List[SplitPhase] = []
    crew_type = getattr(task, "required_crew_type", "PERMANENT_WAY")
    crew_count = getattr(task, "required_crew_count", 2)
    equip = getattr(task, "required_equipment_ids", [])
    block_type = getattr(task, "required_block_type", "TRACK")

    # Phase 1: Site Preparation & Pre-work
    p1_dur = max(45, int(task.estimated_work_minutes * 0.3))
    phases.append(SplitPhase(
        phase_name="Phase 1: Site Isolation, Materials Staging & Pre-Inspection",
        estimated_duration_minutes=p1_dur + setup,
        required_crew_type=crew_type,
        required_crew_count=crew_count,
        equipment_requirements=equip[:1] if equip else [],
        isolation_requirements=[f"{block_type} Isolation - Preliminary"],
        dependency_order=1,
        requires_engineering_validation=True,
    ))

    # Phase 2: Main Engineering Overhaul / Execution
    p2_dur = max(60, int(task.estimated_work_minutes * 0.5))
    phases.append(SplitPhase(
        phase_name="Phase 2: Core Defect Rectification & Structural Work",
        estimated_duration_minutes=p2_dur + setup,
        required_crew_type=crew_type,
        required_crew_count=crew_count,
        equipment_requirements=equip,
        isolation_requirements=[f"{block_type} Track Possession"],
        dependency_order=2,
        requires_engineering_validation=True,
    ))

    # Phase 3: Testing, Calibration & Clearance
    p3_dur = max(45, task.estimated_work_minutes - (p1_dur + p2_dur))
    phases.append(SplitPhase(
        phase_name="Phase 3: Geometry Calibration, Trial Run & Final Clearance",
        estimated_duration_minutes=p3_dur + clearance,
        required_crew_type=crew_type,
        required_crew_count=max(1, crew_count - 1),
        equipment_requirements=equip[-1:] if equip else [],
        isolation_requirements=[f"{block_type} Speed Restriction Clearance"],
        dependency_order=3,
        requires_engineering_validation=True,
    ))

    return SplitMaintenanceProposal(
        original_task_id=task.task_id,
        phases=phases,
        provenance=(
            f"Automated split recommendation: Task total duration ({total_needed}m) "
            f"exceeds single possession window capacity ({threshold}m). "
            f"Requires civil/electrical engineering validation before scheduling."
        ),
    )


def find_co_possession_options(
    task: MaintenanceTask,
    planned_blocks: List[Any],
    corridor_id: str,
) -> List[TrafficRecoveryAction]:
    """Find opportunities to piggyback on existing planned blocks on the corridor."""
    proposals: List[TrafficRecoveryAction] = []
    task_block_type = getattr(task, "required_block_type", "TRACK")

    for blk in planned_blocks:
        b_dict = blk if isinstance(blk, dict) else (blk.model_dump() if hasattr(blk, "model_dump") else blk.__dict__)
        if b_dict.get("corridor_id") != corridor_id:
            continue
        # Only suggest active or proposed blocks
        status = b_dict.get("status", "PROPOSED")
        if status not in ("PROPOSED", "APPROVED", "ACTIVE"):
            continue

        pid = f"REC-COPOSS-{uuid.uuid4().hex[:8].upper()}"
        proposals.append(TrafficRecoveryAction(
            proposal_id=pid,
            action_type=RecoveryActionType.CO_POSSESSION,
            status=RecoveryActionStatus.PROPOSED,
            task_ids=[task.task_id],
            corridor_id=corridor_id,
            reason=(
                f"Combine task {task.task_id} with existing block {b_dict.get('block_id')} "
                f"scheduled from {b_dict.get('start_time')} to {b_dict.get('end_time')}."
            ),
            safety_notes="Requires coordination between respective departmental field supervisors.",
            priority_score=15.0,
            requires_coa_approval=True,
        ))
        if len(proposals) >= 2:
            break

    return proposals


def compute_train_impact_proposals(
    task: MaintenanceTask,
    windows: List[Dict[str, Any]],
    solver_input: Optional[Any],
    store: dict,
) -> List[TrafficRecoveryAction]:
    """
    Generate traffic regulation proposals (Hold, Delay, Divert, Cancel) for affected trains.
    Enforces operational rules:
    - HOLD_AT_LOOP: only when corridor has station_loops data
    - DIVERT: only on multi-track corridors (corridor_tracks >= 2)
    - DELAY: penalty weighted by train priority (HIGHEST > HIGH > LOW)
    - CANCEL: always last resort, requires_coa_approval = True
    """
    proposals: List[TrafficRecoveryAction] = []
    corridor_info = _get_corridor_info(task.corridor_id, store, solver_input)
    n_tracks = _get_corridor_tracks(task.corridor_id, store, solver_input)

    # 1. HOLD_AT_LOOP — check if corridor defines station_loops
    station_loops = corridor_info.get("station_loops")
    if station_loops and len(station_loops) > 0:
        loop_name = station_loops[0] if isinstance(station_loops[0], str) else station_loops[0].get("loop_name", "Loop 1")
        pid_hold = f"REC-HOLD-{uuid.uuid4().hex[:8].upper()}"
        proposals.append(TrafficRecoveryAction(
            proposal_id=pid_hold,
            action_type=RecoveryActionType.HOLD_AT_LOOP,
            status=RecoveryActionStatus.PROPOSED,
            task_ids=[task.task_id],
            corridor_id=task.corridor_id,
            station_or_loop=str(loop_name),
            reason=f"Regulate following freight/passenger service at {loop_name} during maintenance window.",
            safety_notes="Ensure CSR loop clearance and crew working hours limit compliance.",
            priority_score=25.0,
            requires_coa_approval=True,
        ))

    # 2. DIVERT — only on multi-track corridors
    if n_tracks >= 2:
        pid_div = f"REC-DIV-{uuid.uuid4().hex[:8].upper()}"
        proposals.append(TrafficRecoveryAction(
            proposal_id=pid_div,
            action_type=RecoveryActionType.DIVERT,
            status=RecoveryActionStatus.PROPOSED,
            task_ids=[task.task_id],
            corridor_id=task.corridor_id,
            reason=f"Divert train services to adjacent line via crossover on {n_tracks}-track corridor.",
            safety_notes="Impose temporary 30 km/h speed restriction over crossover turnouts.",
            priority_score=20.0,
            requires_coa_approval=True,
        ))

    # 3. DELAY — compute train delay impact with priority weighting
    movements: List[TrainMovement] = store.get("movements", [])
    trains: List[Train] = store.get("trains", [])
    train_lookup: Dict[str, Train] = {t.train_id: t for t in trains if hasattr(t, "train_id")}

    # Pick candidate movements on corridor
    corridor_movements = [m for m in movements if m.corridor_id == task.corridor_id]

    # Group or evaluate movements by priority
    if corridor_movements:
        for m in corridor_movements[:3]:
            t_obj = train_lookup.get(m.train_id)
            priority_class = getattr(t_obj, "priority_class", "MEDIUM") if t_obj else "MEDIUM"
            weight = DEFAULT_PRIORITY_WEIGHTS.get(priority_class, 4.0)
            train_detail = {
                "train_id": m.train_id,
                "train_no": getattr(t_obj, "train_no", m.train_id),
                "train_name": getattr(t_obj, "train_name", "Unknown service"),
                "train_type": getattr(t_obj, "train_type", "Unknown"),
                "priority_class": priority_class,
                "service_date": m.service_date.isoformat() if hasattr(m.service_date, "isoformat") else str(m.service_date),
                "entry_time": m.entry_time.isoformat() if hasattr(m.entry_time, "isoformat") else str(m.entry_time),
                "exit_time": m.exit_time.isoformat() if hasattr(m.exit_time, "isoformat") else str(m.exit_time),
            }

            movement_entry = _naive_datetime(m.entry_time)
            movement_exit = _naive_datetime(m.exit_time)
            overlapping_windows = []
            for window in windows:
                window_start = _naive_datetime(window.get("start_time"))
                window_end = _naive_datetime(window.get("end_time"))
                if not movement_entry or not movement_exit or not window_start or not window_end:
                    continue
                if movement_entry < window_end and movement_exit > window_start:
                    delay_minutes = max(0, int((window_end - movement_entry).total_seconds() / 60) + 1)
                    overlapping_windows.append((delay_minutes, window))

            if not overlapping_windows:
                continue

            est_delay_mins, impact_window = min(overlapping_windows, key=lambda item: item[0])
            # Higher priority trains have strictly higher penalty score
            penalty = round(weight * est_delay_mins, 2)

            pid_del = f"REC-DEL-{uuid.uuid4().hex[:8].upper()}"
            proposals.append(TrafficRecoveryAction(
                proposal_id=pid_del,
                action_type=RecoveryActionType.DELAY,
                status=RecoveryActionStatus.PROPOSED,
                task_ids=[task.task_id],
                corridor_id=task.corridor_id,
                train_ids=[m.train_id],
                affected_train_details=[{**train_detail, "proposed_delay_minutes": est_delay_mins}],
                proposed_delay_minutes=est_delay_mins,
                impact_basis=(
                    f"Calculated from timetable overlap with window {impact_window.get('start_time')}–"
                    f"{impact_window.get('end_time')}; delay moves the service clear of the proposed possession."
                ),
                reason=(
                    f"Propose controlled {int(est_delay_mins)}m regulation for Train {m.train_id} "
                    f"({priority_class}) to open required maintenance window."
                ),
                safety_notes="Subject to section controller regulation and platform pathing.",
                priority_score=penalty,
                requires_coa_approval=True,
            ))
    # Do not invent a delay when there is no verified movement/window overlap.

    # 4. CANCEL — always last resort, strictly requires COA approval
    pid_cnc = f"REC-CNC-{uuid.uuid4().hex[:8].upper()}"
    cancellation_movements = []
    seen_train_ids = set()
    for movement in corridor_movements:
        movement_entry = _naive_datetime(movement.entry_time)
        movement_exit = _naive_datetime(movement.exit_time)
        overlaps_recovery_window = any(
            movement_entry and movement_exit
            and (window_start := _naive_datetime(window.get("start_time")))
            and (window_end := _naive_datetime(window.get("end_time")))
            and movement_entry < window_end
            and movement_exit > window_start
            for window in windows
        )
        if windows and not overlaps_recovery_window:
            continue
        if movement.train_id in seen_train_ids:
            continue
        seen_train_ids.add(movement.train_id)
        train_obj = train_lookup.get(movement.train_id)
        cancellation_movements.append({
            "train_id": movement.train_id,
            "train_no": getattr(train_obj, "train_no", movement.train_id),
            "train_name": getattr(train_obj, "train_name", "Unknown service"),
            "train_type": getattr(train_obj, "train_type", "Unknown"),
            "priority_class": getattr(train_obj, "priority_class", "MEDIUM"),
            "service_date": movement.service_date.isoformat() if hasattr(movement.service_date, "isoformat") else str(movement.service_date),
            "entry_time": movement.entry_time.isoformat() if hasattr(movement.entry_time, "isoformat") else str(movement.entry_time),
            "exit_time": movement.exit_time.isoformat() if hasattr(movement.exit_time, "isoformat") else str(movement.exit_time),
        })
        if len(cancellation_movements) >= 10:
            break
    proposals.append(TrafficRecoveryAction(
        proposal_id=pid_cnc,
        action_type=RecoveryActionType.CANCEL,
        status=RecoveryActionStatus.PROPOSED,
        task_ids=[task.task_id],
        corridor_id=task.corridor_id,
        train_ids=[item["train_id"] for item in cancellation_movements],
        affected_train_details=cancellation_movements,
        reason=(
            "Last-resort proposal: Cancel non-essential freight or local shuttle service "
            f"to execute safety-critical maintenance. Review {len(cancellation_movements)} affected service(s) before deciding."
        ),
        safety_notes="Extreme disruption; requires Chief Operations Manager (COM) authorization.",
        priority_score=200.0,
        requires_coa_approval=True,
    ))

    return proposals


def generate_recovery_plan(
    task: MaintenanceTask,
    solver_result: Any,
    solver_input: Optional[Any],
    store: dict,
) -> RecoveryPlan:
    """
    Generate a full recovery plan for a single deferred task.
    Recommends the least disruptive viable operational action.
    """
    corridor_tracks = getattr(solver_input, "corridor_tracks", {}) if solver_input else {}
    next_wins = find_next_windows(task, store, corridor_tracks, count=3)
    split_prop = propose_split_maintenance(task)

    planned_blocks = getattr(solver_result, "planned_blocks", []) if solver_result else []
    co_poss = find_co_possession_options(task, planned_blocks, task.corridor_id)
    traffic_actions = compute_train_impact_proposals(task, next_wins, solver_input, store)

    all_actions: List[TrafficRecoveryAction] = []

    # 1. Action for NEXT_WINDOW if available
    if next_wins:
        top_w = next_wins[0]
        pid_next = f"REC-WIN-{uuid.uuid4().hex[:8].upper()}"
        all_actions.append(TrafficRecoveryAction(
            proposal_id=pid_next,
            action_type=RecoveryActionType.NEXT_WINDOW,
            status=RecoveryActionStatus.PROPOSED,
            task_ids=[task.task_id],
            corridor_id=task.corridor_id,
            affected_train_details=top_w.get("affected_train_details", []),
            window_details=top_w,
            impact_basis=(
                f"Assessed against the proposed possession window {top_w.get('start_time')}–"
                f"{top_w.get('end_time')}; conflict cost {top_w.get('conflict_cost', 0.0)}."
            ),
            reason=f"Schedule in next available window starting {top_w.get('start_time')} ({top_w.get('duration_minutes')}m).",
            priority_score=float(top_w.get("conflict_cost", 5.0)),
            requires_coa_approval=True,
        ))

    # 2. Action for SPLIT_MAINTENANCE if proposed
    if split_prop:
        pid_split = f"REC-SPLIT-{uuid.uuid4().hex[:8].upper()}"
        all_actions.append(TrafficRecoveryAction(
            proposal_id=pid_split,
            action_type=RecoveryActionType.SPLIT_MAINTENANCE,
            status=RecoveryActionStatus.PROPOSED,
            task_ids=[task.task_id],
            corridor_id=task.corridor_id,
            reason=(
                f"Split work into {len(split_prop.phases)} sequential phases. "
                f"Allows execution across shorter possession gaps."
            ),
            safety_notes="Requires engineering validation of intermediate track stability before adoption.",
            split_phases=[phase.model_dump() for phase in split_prop.phases],
            split_provenance=split_prop.provenance,
            priority_score=10.0,
            requires_coa_approval=True,
        ))

    # 3. Add co-possession actions
    all_actions.extend(co_poss)

    # 4. Add traffic impact actions (Hold, Delay, Divert, Cancel)
    all_actions.extend(traffic_actions)

    # Determine recommended action:
    # Hierarchy of preference: NEXT_WINDOW -> SPLIT_MAINTENANCE -> DIVERT -> CO_POSSESSION -> HOLD_AT_LOOP -> DELAY -> CANCEL
    recommended: Optional[TrafficRecoveryAction] = None
    pref_order = [
        RecoveryActionType.NEXT_WINDOW,
        RecoveryActionType.SPLIT_MAINTENANCE,
        RecoveryActionType.DIVERT,
        RecoveryActionType.CO_POSSESSION,
        RecoveryActionType.HOLD_AT_LOOP,
        RecoveryActionType.DELAY,
        RecoveryActionType.CANCEL,
    ]

    for p_type in pref_order:
        matches = [a for a in all_actions if a.action_type == p_type]
        if matches:
            # Pick lowest priority_score among matches
            recommended = min(matches, key=lambda a: a.priority_score)
            break

    if not recommended and all_actions:
        recommended = all_actions[0]

    alternatives = [a for a in all_actions if a != recommended]

    deferral_reasons = getattr(solver_result, "deferral_reasons", {}) if solver_result else {}
    failure_reason = deferral_reasons.get(
        task.task_id,
        "Task deferred: no possession window within horizon satisfies duration, resource, and conflict constraints."
    )

    is_safety_critical = getattr(task, "safety_critical", False) or getattr(task, "severity", None) == Severity.CRITICAL

    return RecoveryPlan(
        task_id=task.task_id,
        corridor_id=task.corridor_id,
        failure_reason=failure_reason,
        recommended_action=recommended,
        alternatives=alternatives,
        next_windows=next_wins,
        split_proposal=split_prop,
        affected_trains=[{"train_id": tid} for a in all_actions for tid in a.train_ids],
        escalation_required=is_safety_critical,
        human_approval_required=True,
    )


def get_recovery_proposals_for_plan(
    solver_result: Any,
    solver_input: Optional[Any],
    store: dict,
) -> List[RecoveryPlan]:
    """
    Produce recovery plans for all unscheduled/deferred tasks in the solved plan.
    Also records proposals to SQLite recovery_proposals table for persistence.
    """
    from app.db.database import SessionLocal
    from app.db.sync import save_recovery_proposal_to_db

    unscheduled_ids = getattr(solver_result, "unscheduled_tasks", []) if solver_result else []
    all_tasks: List[MaintenanceTask] = store.get("tasks", [])
    task_map: Dict[str, MaintenanceTask] = {t.task_id: t for t in all_tasks if hasattr(t, "task_id")}

    plans: List[RecoveryPlan] = []
    db = SessionLocal()

    try:
        for tid in unscheduled_ids:
            task = task_map.get(tid)
            if not task:
                continue
            plan = generate_recovery_plan(task, solver_result, solver_input, store)
            plans.append(plan)

            # Persist recommended and alternative actions
            actions_to_save = []
            if plan.recommended_action:
                actions_to_save.append(plan.recommended_action)
            actions_to_save.extend(plan.alternatives)

            for act in actions_to_save:
                try:
                    act_dict = act.model_dump()
                    act_dict["proposal_data"] = act.model_dump()
                    save_recovery_proposal_to_db(db, act_dict)
                except Exception as e:
                    logger.warning(f"Could not persist recovery action {act.proposal_id}: {e}")
    finally:
        db.close()

    return plans
