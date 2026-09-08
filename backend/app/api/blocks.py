"""
Planned Blocks API — stores, approves, rejects and locks planned blocks
produced by the CP-SAT solver.

All state updates (status, locks, approvals, rejections, audits) are persisted
to the PostgreSQL/SQLite database so approved/locked blocks survive server restarts.
"""

from datetime import datetime, timezone
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.data import get_data_store
from app.auth.jwt_handler import get_current_user
from app.auth.models import User, UserRole
from app.db.database import SessionLocal
from app.db.sync import (
    save_planned_block_to_db,
    save_audit_log_to_db,
    delete_planned_block_from_db,
)
from app.schemas.enums import PlannedBlockStatus

router = APIRouter()


# ── Request / Response models ──────────────────────────────────────────────

class StoreBlocksRequest(BaseModel):
    """Payload to persist solver output blocks into the registry."""
    blocks: List[dict] = Field(..., min_length=1)
    plan_id: str = ""
    actor: str = "CP-SAT Solver"


class ApproveRequest(BaseModel):
    inspector: str = Field(..., min_length=2, description="Name/ID of the approving officer")
    conditions: Optional[str] = Field(None, description="Any conditions attached to the approval")


class RejectRequest(BaseModel):
    inspector: str = Field(..., min_length=2)
    reason: str = Field(..., min_length=5, description="Reason for rejection")


class UnlockRequest(BaseModel):
    actor: str = Field(..., min_length=2)
    reason: str = Field(..., min_length=5)


# ── Helpers ────────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _audit(store: dict, action: str, entity_id: str, actor: str,
           before: Optional[dict], after: Optional[dict], reason: str = "") -> None:
    """Append an audit record to the store and DB."""
    audit_entry = {
        "audit_id":   f"AUD-{uuid.uuid4().hex[:10].upper()}",
        "timestamp":  _now_iso(),
        "entity_type": "PlannedBlock",
        "entity_id":  entity_id,
        "action":     action,
        "actor":      actor,
        "reason":     reason,
        "before":     before,
        "after":      after,
    }
    store.setdefault("block_approval_audits", []).append(audit_entry)

    db = SessionLocal()
    try:
        save_audit_log_to_db(db, audit_entry)
    finally:
        db.close()


def _get_block(store: dict, block_id: str) -> dict:
    blocks = store.get("planned_blocks", {})
    block = blocks.get(block_id)
    if not block:
        raise HTTPException(status_code=404, detail=f"Block {block_id} not found")
    return block


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/", summary="Store planned blocks from solver output")
def store_blocks(request: StoreBlocksRequest,
                 current_user: User = Depends(get_current_user)):
    """Persist solver output blocks into the registry. Requires authentication."""
    store = get_data_store()
    registry = store.setdefault("planned_blocks", {})

    stored = []
    db = SessionLocal()
    try:
        for b in request.blocks:
            block_id = b.get("block_id", f"BLK-{uuid.uuid4().hex[:8].upper()}")
            # Preserve existing approval status if block already registered
            existing = registry.get(block_id, {})
            entry = {
                **b,
                "block_id": block_id,
                "status": existing.get("status", "PROPOSED"),
                "locked": existing.get("locked", False),
                "approval": existing.get("approval", None),
                "rejection": existing.get("rejection", None),
                "stored_at": existing.get("stored_at", _now_iso()),
            }
            registry[block_id] = entry
            save_planned_block_to_db(db, entry)
            stored.append(block_id)

            if not existing:
                _audit(store, "STORE", block_id, request.actor, None,
                       {"status": "PROPOSED"}, "Block stored from solver output")
    finally:
        db.close()

    return {"stored": len(stored), "block_ids": stored}


@router.get("/", summary="List all planned blocks")
def list_blocks(
    status: Optional[str] = Query(None),
    corridor_id: Optional[str] = Query(None),
    locked: Optional[bool] = Query(None),
    current_user: User = Depends(get_current_user),
):
    """Return all stored planned blocks with optional filters."""
    store = get_data_store()
    blocks = list(store.get("planned_blocks", {}).values())

    if status:
        blocks = [b for b in blocks if b.get("status", "").upper() == status.upper()]
    if corridor_id:
        blocks = [b for b in blocks if b.get("corridor_id") == corridor_id]
    if locked is not None:
        blocks = [b for b in blocks if b.get("locked", False) == locked]

    blocks.sort(key=lambda b: str(b.get("date", "")), reverse=True)
    return {
        "count": len(blocks),
        "blocks": blocks,
        "summary": {
            "PROPOSED":  sum(1 for b in blocks if b.get("status") == "PROPOSED"),
            "APPROVED":  sum(1 for b in blocks if b.get("status") == "APPROVED"),
            "REJECTED":  sum(1 for b in blocks if b.get("status") == "REJECTED"),
            "ACTIVE":    sum(1 for b in blocks if b.get("status") == "ACTIVE"),
            "locked":    sum(1 for b in blocks if b.get("locked")),
        },
    }


@router.get("/{block_id}", summary="Get a single planned block")
def get_block(block_id: str, current_user: User = Depends(get_current_user)):
    store = get_data_store()
    return _get_block(store, block_id)


@router.post("/{block_id}/approve", summary="Approve and lock a planned block")
def approve_block(block_id: str, request: ApproveRequest,
                  current_user: User = Depends(get_current_user)):
    """
    Mark a block as APPROVED. Only ADMIN and COA_TRAFFIC roles can approve.
    """
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(
            status_code=403,
            detail=f"Role '{current_user.role}' is not authorised to approve blocks. "
                   "Required: COA_TRAFFIC or ADMIN."
        )
    store = get_data_store()
    block = _get_block(store, block_id)

    if block.get("status") == "APPROVED":
        raise HTTPException(status_code=400, detail="Block is already approved")

    before = {
        "status": block.get("status"),
        "locked": block.get("locked"),
    }

    block["status"] = "APPROVED"
    block["locked"] = True
    block["approval"] = {
        "inspector":   request.inspector,
        "approved_at": _now_iso(),
        "conditions":  request.conditions or "",
    }
    block["rejection"] = None  # Clear any previous rejection
    store["planned_blocks"][block_id] = block

    # Update DB
    db = SessionLocal()
    try:
        save_planned_block_to_db(db, block)
    finally:
        db.close()

    # Update source task statuses to PLANNED
    task_ids = block.get("task_ids", [])
    if task_ids:
        tasks = store.get("tasks", [])
        for i, t in enumerate(tasks):
            if t.task_id in task_ids and t.status.value == "OPEN":
                store["tasks"][i] = t.model_copy(update={"status": "PLANNED"})

    after = {
        "status": "APPROVED",
        "locked": True,
        "inspector": request.inspector,
    }
    _audit(store, "APPROVE", block_id, request.inspector, before, after,
           request.conditions or "Block approved for execution")

    return {
        "block_id":  block_id,
        "status":    "APPROVED",
        "locked":    True,
        "inspector": request.inspector,
        "approved_at": block["approval"]["approved_at"],
        "tasks_updated_to_planned": len(task_ids),
        "message": f"Block {block_id} approved and locked by {request.inspector}",
    }


@router.post("/{block_id}/reject", summary="Reject a planned block")
def reject_block(block_id: str, request: RejectRequest,
                 current_user: User = Depends(get_current_user)):
    """
    Reject a planned block. Only ADMIN and COA_TRAFFIC roles can reject.
    """
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(
            status_code=403,
            detail=f"Role '{current_user.role}' is not authorised to reject blocks. "
                   "Required: COA_TRAFFIC or ADMIN."
        )
    store = get_data_store()
    block = _get_block(store, block_id)

    if block.get("status") == "REJECTED":
        raise HTTPException(status_code=400, detail="Block is already rejected")

    before = {
        "status": block.get("status"),
        "locked": block.get("locked"),
    }

    block["status"] = "REJECTED"
    block["locked"] = False
    block["rejection"] = {
        "inspector":   request.inspector,
        "rejected_at": _now_iso(),
        "reason":      request.reason,
    }
    block["approval"] = None
    store["planned_blocks"][block_id] = block

    db = SessionLocal()
    try:
        save_planned_block_to_db(db, block)
    finally:
        db.close()

    # Return source tasks to OPEN so solver can reschedule in next cycle
    task_ids = block.get("task_ids", [])
    if task_ids:
        tasks = store.get("tasks", [])
        for i, t in enumerate(tasks):
            if t.task_id in task_ids and t.status.value == "PLANNED":
                store["tasks"][i] = t.model_copy(update={"status": "OPEN"})

    after = {"status": "REJECTED", "reason": request.reason}
    _audit(store, "REJECT", block_id, request.inspector, before, after, request.reason)

    return {
        "block_id":    block_id,
        "status":      "REJECTED",
        "inspector":   request.inspector,
        "rejected_at": block["rejection"]["rejected_at"],
        "reason":      request.reason,
        "tasks_returned_to_open": len(task_ids),
        "message": f"Block {block_id} rejected by {request.inspector}. Tasks returned to open backlog.",
    }


@router.post("/{block_id}/lock", summary="Manually lock an approved block")
def lock_block(block_id: str, actor: str = Query(..., min_length=2),
               current_user: User = Depends(get_current_user)):
    """Lock an approved block. Only ADMIN."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only ADMIN can manually lock blocks.")
    store = get_data_store()
    block = _get_block(store, block_id)

    if block.get("status") not in ("APPROVED", "ACTIVE"):
        raise HTTPException(
            status_code=400,
            detail="Only APPROVED or ACTIVE blocks can be locked"
        )

    before = {"locked": block.get("locked")}
    block["locked"] = True
    store["planned_blocks"][block_id] = block

    db = SessionLocal()
    try:
        save_planned_block_to_db(db, block)
    finally:
        db.close()

    _audit(store, "LOCK", block_id, actor, before, {"locked": True}, "Manually locked")

    return {"block_id": block_id, "locked": True, "actor": actor}


@router.post("/{block_id}/unlock", summary="Unlock a block for re-planning")
def unlock_block(block_id: str, request: UnlockRequest,
                 current_user: User = Depends(get_current_user)):
    """Unlock a block. Only ADMIN."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only ADMIN can unlock blocks.")
    store = get_data_store()
    block = _get_block(store, block_id)

    before = {"locked": block.get("locked"), "status": block.get("status")}
    block["locked"] = False
    block["status"] = "PROPOSED"
    store["planned_blocks"][block_id] = block

    db = SessionLocal()
    try:
        save_planned_block_to_db(db, block)
    finally:
        db.close()

    _audit(store, "UNLOCK", block_id, request.actor, before,
           {"locked": False, "status": "PROPOSED"}, request.reason)

    return {
        "block_id": block_id,
        "locked": False,
        "status": "PROPOSED",
        "message": f"Block unlocked by {request.actor}. Will be re-evaluated in next planning cycle.",
    }


@router.delete("/{block_id}", summary="Delete a proposed or rejected block")
def delete_block(block_id: str, actor: str = Query(..., min_length=2),
                 current_user: User = Depends(get_current_user)):
    """Remove a block. Only ADMIN."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only ADMIN can delete blocks.")
    store = get_data_store()
    block = _get_block(store, block_id)

    if block.get("status") in ("APPROVED", "ACTIVE"):
        raise HTTPException(
            status_code=400,
            detail="Cannot delete an APPROVED or ACTIVE block. Reject it first."
        )

    del store["planned_blocks"][block_id]

    db = SessionLocal()
    try:
        delete_planned_block_from_db(db, block_id)
    finally:
        db.close()

    _audit(store, "DELETE", block_id, actor,
           {"status": block.get("status")}, None, "Block deleted from registry")

    return {"block_id": block_id, "deleted": True}
