"""
Audit Trail API — read-only view of every action on the planning system.

Every approve, reject, lock, unlock, assess and decision action
writes to the store["block_approval_audits"] list automatically.
This endpoint exposes that log for operator review, accountability
checks, and CAG-style traceability.

Endpoints
---------
GET  /api/audit/                  — full audit log (newest first, filterable)
GET  /api/audit/block/{block_id}  — all events for a specific block
GET  /api/audit/stats             — summary counts by action type
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from app.api.data import get_data_store
from app.auth.jwt_handler import require_system

router = APIRouter(dependencies=[Depends(require_system("planner"))])


@router.get("/", summary="Full audit trail for all block actions")
def list_audit_logs(
    action: Optional[str] = Query(None, description="Filter by action type: APPROVE, REJECT, ASSESS, LOCK, etc."),
    actor: Optional[str] = Query(None, description="Filter by actor/inspector name"),
    entity_id: Optional[str] = Query(None, description="Filter by block or assessment ID"),
    limit: int = Query(100, ge=1, le=500, description="Max records to return"),
):
    """
    Returns the complete audit trail, newest entries first.

    Every significant action — assess, approve, reject, lock, unlock, delete —
    is recorded here with timestamp, actor, entity ID, before/after state, and reason.
    This satisfies the traceability requirement for government operations.
    """
    store = get_data_store()
    logs = list(store.get("block_approval_audits", []))

    # Apply filters
    if action:
        logs = [l for l in logs if l.get("action", "").upper() == action.upper()]
    if actor:
        logs = [l for l in logs if actor.lower() in l.get("actor", "").lower()]
    if entity_id:
        logs = [l for l in logs if l.get("entity_id") == entity_id]

    # Newest first
    logs.sort(key=lambda l: l.get("timestamp", ""), reverse=True)
    logs = logs[:limit]

    return {
        "count": len(logs),
        "total_unfiltered": len(store.get("block_approval_audits", [])),
        "logs": logs,
    }


@router.get("/block/{block_id}", summary="Audit history for a specific block")
def block_audit(block_id: str):
    """All audit entries for a specific block ID, chronological order."""
    store = get_data_store()
    logs = [
        l for l in store.get("block_approval_audits", [])
        if l.get("entity_id") == block_id
    ]
    logs.sort(key=lambda l: l.get("timestamp", ""))
    return {
        "block_id": block_id,
        "event_count": len(logs),
        "history": logs,
    }


@router.get("/stats", summary="Audit trail summary statistics")
def audit_stats():
    """Counts of each action type — useful for the operations dashboard."""
    store = get_data_store()
    logs = store.get("block_approval_audits", [])

    from collections import Counter
    by_action = Counter(l.get("action", "UNKNOWN") for l in logs)
    by_actor  = Counter(l.get("actor",  "UNKNOWN") for l in logs)

    return {
        "total_events": len(logs),
        "by_action": dict(by_action),
        "by_actor":  dict(by_actor.most_common(10)),
        "approved_blocks":  by_action.get("APPROVE", 0),
        "rejected_blocks":  by_action.get("REJECT",  0),
        "locked_blocks":    by_action.get("LOCK",    0),
        "assessments_run":  by_action.get("ASSESS",  0),
    }
