"""
Traffic Recovery API Endpoints.

Provides decision-support endpoints for reviewing and approving/rejecting
traffic recovery proposals for deferred maintenance tasks.

RailFlow never autonomously regulates railway services. All proposals require
explicit human authorization from COA/Traffic Controllers.
"""

from datetime import date, datetime, timezone
import logging
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.data import get_data_store, refresh_resource_data
from app.auth.jwt_handler import get_current_user, require_system
from app.auth.models import User, UserRole
from app.db.database import SessionLocal
from app.db.models import RecoveryProposalModel
from app.db.sync import (
    get_latest_planning_run,
    get_recovery_proposals,
    save_audit_log_to_db,
    save_recovery_proposal_to_db,
    update_recovery_decision,
)
from app.schemas.recovery import (
    RecoveryDecisionRequest,
    RecoveryPlan,
    TrafficRecoveryAction,
)
from app.services.traffic_recovery import (
    generate_recovery_plan,
    get_recovery_proposals_for_plan,
    find_next_windows,
    propose_split_maintenance,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _attach_impact_manifest(proposals: List[dict], store: dict) -> List[dict]:
    """Backfill train-level evidence for proposals persisted before the manifest existed."""
    trains = {getattr(train, "train_id", ""): train for train in store.get("trains", [])}
    movements = store.get("movements", [])
    for proposal in proposals:
        if proposal.get("action_type") not in ("DELAY", "CANCEL") or proposal.get("affected_train_details"):
            continue
        target_ids = set(proposal.get("train_ids") or [])
        details = []
        seen = set()
        for movement in movements:
            if movement.corridor_id != proposal.get("corridor_id") or movement.train_id in seen:
                continue
            if target_ids and movement.train_id not in target_ids:
                continue
            seen.add(movement.train_id)
            train = trains.get(movement.train_id)
            details.append({
                "train_id": movement.train_id,
                "train_no": getattr(train, "train_no", movement.train_id),
                "train_name": getattr(train, "train_name", "Unknown service"),
                "train_type": getattr(train, "train_type", "Unknown"),
                "priority_class": getattr(train, "priority_class", "MEDIUM"),
                "service_date": movement.service_date.isoformat(),
                "entry_time": movement.entry_time.isoformat(),
                "exit_time": movement.exit_time.isoformat(),
                "proposed_delay_minutes": proposal.get("proposed_delay_minutes", 0),
            })
            if len(details) >= 10:
                break
        proposal["affected_train_details"] = details
        if not proposal.get("train_ids"):
            proposal["train_ids"] = [detail["train_id"] for detail in details]
    return proposals


def _attach_split_manifest(proposals: List[dict], store: dict) -> List[dict]:
    """Backfill the execution phases for older persisted split proposals."""
    tasks = {getattr(task, "task_id", ""): task for task in store.get("tasks", [])}
    for proposal in proposals:
        if proposal.get("action_type") != "SPLIT_MAINTENANCE" or proposal.get("split_phases"):
            continue
        task = tasks.get(proposal.get("task_id"))
        split = propose_split_maintenance(task) if task else None
        if split:
            proposal["split_phases"] = [phase.model_dump() for phase in split.phases]
            proposal["split_provenance"] = split.provenance
    return proposals


def _attach_window_manifest(proposals: List[dict], store: dict) -> List[dict]:
    """Backfill possession-window evidence for older next-window proposals."""
    tasks = {getattr(task, "task_id", ""): task for task in store.get("tasks", [])}
    for proposal in proposals:
        if proposal.get("action_type") != "NEXT_WINDOW" or proposal.get("window_details"):
            continue
        task = tasks.get(proposal.get("task_id"))
        windows = find_next_windows(task, store, count=1) if task else []
        if windows:
            proposal["window_details"] = windows[0]
            proposal["affected_train_details"] = windows[0].get("affected_train_details", [])
            proposal["impact_basis"] = (
                f"Assessed against the proposed possession window {windows[0].get('start_time')}–"
                f"{windows[0].get('end_time')}; conflict cost {windows[0].get('conflict_cost', 0.0)}."
            )
    return proposals


@router.get("/proposals", summary="Get recovery proposals for deferred maintenance tasks")
def get_proposals_endpoint(
    task_id: Optional[str] = Query(None, description="Optional task ID filter"),
    status: Optional[str] = Query(None, description="Optional proposal status filter"),
    current_user: User = Depends(get_current_user),
):
    """
    Returns traffic recovery proposals for unscheduled/deferred tasks.
    Requires COA_TRAFFIC role.
    Read-only: never mutates railway schedules or train movements.
    """
    if current_user.role != UserRole.COA_TRAFFIC:
        raise HTTPException(
            status_code=403,
            detail="Only COA_TRAFFIC can view traffic recovery proposals.",
        )

    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data store loaded.")
    refresh_resource_data(store)

    db = SessionLocal()
    try:
        # Check existing stored proposals in DB
        db_proposals = get_recovery_proposals(db, status=status, task_id=task_id)

        # If DB has proposals, return them
        if db_proposals:
            db_proposals = _attach_impact_manifest(db_proposals, store)
            db_proposals = _attach_split_manifest(db_proposals, store)
            return {"count": len(db_proposals), "proposals": _attach_window_manifest(db_proposals, store)}

        # Otherwise, inspect latest planning run or deferred tasks in store
        latest_run = get_latest_planning_run(db)
        plans: List[RecoveryPlan] = []

        if latest_run and latest_run.get("result_snapshot"):
            snapshot = latest_run["result_snapshot"]
            unscheduled_ids = snapshot.get("unscheduled_task_ids", [])
            deferral_reasons = snapshot.get("deferral_reasons", {})

            class DummyResult:
                def __init__(self, unscheduled, reasons):
                    self.unscheduled_tasks = unscheduled
                    self.deferral_reasons = reasons
                    self.planned_blocks = []

            dummy_result = DummyResult(unscheduled_ids, deferral_reasons)
            plans = get_recovery_proposals_for_plan(dummy_result, None, store)
        else:
            # Check open tasks in store directly
            open_tasks = [t for t in store.get("tasks", []) if getattr(t, "status", None) in ("OPEN", "DEFERRED")]
            for t in open_tasks[:5]:
                p = generate_recovery_plan(t, None, None, store)
                plans.append(p)

        # Retrieve newly persisted proposals from DB
        refreshed = get_recovery_proposals(db, status=status, task_id=task_id)
        if refreshed:
            refreshed = _attach_impact_manifest(refreshed, store)
            refreshed = _attach_split_manifest(refreshed, store)
            return {"count": len(refreshed), "proposals": _attach_window_manifest(refreshed, store)}

        return {"count": len(plans), "proposals": [p.model_dump() for p in plans]}
    finally:
        db.close()


@router.post("/{proposal_id}/decision", summary="Submit human approval/rejection for recovery proposal")
def submit_recovery_decision_endpoint(
    proposal_id: str,
    req: RecoveryDecisionRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Record human decision on a traffic recovery proposal.
    Requires COA_TRAFFIC role.
    If APPROVED and action type is DELAY or CANCEL, triggers protected re-plan.
    HOLD_AT_LOOP and DIVERT are advisory decisions recorded in audit log.
    """
    if current_user.role != UserRole.COA_TRAFFIC:
        raise HTTPException(
            status_code=403,
            detail="Only COA_TRAFFIC can approve or reject traffic recovery proposals.",
        )

    db = SessionLocal()
    try:
        rec = db.query(RecoveryProposalModel).filter_by(proposal_id=proposal_id).first()
        if not rec:
            raise HTTPException(
                status_code=404,
                detail=f"Recovery proposal {proposal_id} not found.",
            )

        decision_data = {
            "decision": req.decision,
            "inspector": req.inspector,
            "reason": req.reason,
            "decided_at": datetime.now(timezone.utc).isoformat(),
            "decided_by": current_user.username,
            "role": current_user.role.value,
        }

        updated = update_recovery_decision(db, proposal_id, decision_data)

        # Record structured audit log entry
        audit_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": f"{req.inspector} ({current_user.username})",
            "action": f"RECOVERY_{req.decision}",
            "entity_type": "RECOVERY_PROPOSAL",
            "entity_id": proposal_id,
            "details": {
                "action_type": rec.action_type,
                "task_id": rec.task_id,
                "corridor_id": rec.corridor_id,
                "decision": req.decision,
                "inspector": req.inspector,
                "reason": req.reason,
            },
        }
        save_audit_log_to_db(db, audit_entry)

        replan_summary = None

        # If APPROVED and action type is DELAY or CANCEL, trigger re-plan path
        if req.decision == "APPROVED" and rec.action_type in ("DELAY", "CANCEL"):
            proposal_dict = rec.proposal_data if isinstance(rec.proposal_data, dict) else {}
            train_ids = proposal_dict.get("train_ids", [])
            delay_mins = int(proposal_dict.get("proposed_delay_minutes", 20))
            corridor_id = rec.corridor_id

            store = get_data_store()
            if store and train_ids:
                train_id = train_ids[0]
                train_obj = next(
                    (t for t in store.get("trains", []) if t.train_id == train_id or getattr(t, "train_no", "") == train_id),
                    None
                )
                if train_obj:
                    # Find matching movement
                    matching = [
                        m for m in store.get("movements", [])
                        if m.train_id == train_obj.train_id and m.corridor_id == corridor_id
                    ]
                    if matching:
                        mv = matching[0]
                        from app.api.events import TrainEvent, TrainEventType, ingest_event
                        ev_type = TrainEventType.DELAY if rec.action_type == "DELAY" else TrainEventType.CANCEL
                        ev = TrainEvent(
                            event_type=ev_type,
                            train_number=train_obj.train_no,
                            corridor_id=corridor_id,
                            delay_minutes=delay_mins if ev_type == TrainEventType.DELAY else 0,
                            date=mv.service_date or mv.entry_time.date(),
                        )
                        try:
                            replan_summary = ingest_event(
                                event=ev,
                                scheduler="cpsat",
                                current_user=current_user,
                            )
                        except Exception as e:
                            logger.error(f"Re-plan ingestion failed for proposal {proposal_id}: {e}")
                            replan_summary = {"replan_error": str(e)}

        return {
            "status": "success",
            "proposal_id": proposal_id,
            "decision": decision_data,
            "proposal": updated,
            "replan": replan_summary,
        }
    finally:
        db.close()
