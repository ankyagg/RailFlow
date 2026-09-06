"""
Planned Blocks API — stores, approves, rejects and locks planned blocks
produced by the CP-SAT solver.

This is the bridge between the optimizer output (ephemeral) and the
human approval workflow (persistent). Once a block is approved here:
  • Its status flips to APPROVED
  • It is stored in the data_store["planned_blocks"] registry
  • The solver will treat it as locked in future re-planning cycles
  • An audit entry is written automatically

Endpoints
---------
POST   /api/blocks/                         — store solver output blocks
GET    /api/blocks/                         — list stored blocks (filterable)
GET    /api/blocks/{block_id}               — single block detail
POST   /api/blocks/{block_id}/approve       — approve + lock
POST   /api/blocks/{block_id}/reject        — reject with reason
POST   /api/blocks/{block_id}/lock          — manually lock an approved block
POST   /api/blocks/{block_id}/unlock        — unlock for re-planning
DELETE /api/blocks/{block_id}               — remove a proposed/rejected block
"""

from datetime import datetime, timezone
from typing import List, Optional
import uuid

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.data import get_data_store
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
    """Append an audit record to the store."""
    store.setdefault("block_approval_audits", []).append({
        "audit_id":   f"AUD-{uuid.uuid4().hex[:10].upper()}",
        "timestamp":  _now_iso(),
        "entity_type": "PlannedBlock",
        "entity_id":  entity_id,
        "action":     action,
        "actor":      actor,
        "reason":     reason,
        "before":     before,
        "after":      after,
    })


def _get_block(store: dict, block_id: str) -> dict:
    blocks = store.get("planned_blocks", {})
    block = blocks.get(block_id)
    if not block:
        raise HTTPException(status_code=404, detail=f"Block {block_id} not found")
    return block


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/", summary="Store planned blocks from solver output")
def store_blocks(request: StoreBlocksRequest):
    """
    Persist solver output blocks into the in-memory registry.
    Called automatically by the solver endpoint — also usable directly.
    """
    store = get_data_store()
    registry = store.setdefault("planned_blocks", {})

    stored = []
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
        stored.append(block_id)

        if not existing:
            _audit(store, "STORE", block_id, request.actor, None,
                   {"status": "PROPOSED"}, "Block stored from solver output")

    return {"stored": len(stored), "block_ids": stored}


@router.get("/", summary="List all planned blocks")
def list_blocks(
    status: Optional[str] = Query(None, description="Filter by status: PROPOSED, APPROVED, REJECTED"),
    corridor_id: Optional[str] = Query(None),
    locked: Optional[bool] = Query(None),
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

    blocks.sort(key=lambda b: b.get("date", ""), reverse=True)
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
def get_block(block_id: str):
    store = get_data_store()
    return _get_block(store, block_id)


@router.post("/{block_id}/approve", summary="Approve and lock a planned block")
def approve_block(block_id: str, request: ApproveRequest):
    """
    Mark a planned block as APPROVED and lock it.

    Impact:
    - Status changes PROPOSED → APPROVED
    - locked = True (solver will not reschedule this block)
    - Audit entry written with approver name and timestamp
    - If block has source tasks, their status is updated to PLANNED
    """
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

    # Update source task statuses to PLANNED
    task_ids = block.get("task_ids", [])
    if task_ids:
        tasks = store.get("tasks", [])
        updated = 0
        for i, t in enumerate(tasks):
            if t.task_id in task_ids and t.status.value == "OPEN":
                store["tasks"][i] = t.model_copy(update={"status": "PLANNED"})
                updated += 1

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
def reject_block(block_id: str, request: RejectRequest):
    """
    Reject a planned block.

    Impact:
    - Status changes to REJECTED
    - locked = False (block freed for re-planning)
    - Source tasks return to OPEN so solver can reschedule them
    - Audit entry written with reason
    """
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
def lock_block(block_id: str, actor: str = Query(..., min_length=2)):
    """Lock an approved block to prevent re-planning."""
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
    _audit(store, "LOCK", block_id, actor, before, {"locked": True}, "Manually locked")

    return {"block_id": block_id, "locked": True, "actor": actor}


@router.post("/{block_id}/unlock", summary="Unlock a block for re-planning")
def unlock_block(block_id: str, request: UnlockRequest):
    """
    Unlock a block so the solver can reschedule it.
    Requires an explicit reason — this is a safety-sensitive action.
    """
    store = get_data_store()
    block = _get_block(store, block_id)

    before = {"locked": block.get("locked"), "status": block.get("status")}
    block["locked"] = False
    block["status"] = "PROPOSED"  # Reset to proposed for re-evaluation
    store["planned_blocks"][block_id] = block
    _audit(store, "UNLOCK", block_id, request.actor, before,
           {"locked": False, "status": "PROPOSED"}, request.reason)

    return {
        "block_id": block_id,
        "locked": False,
        "status": "PROPOSED",
        "message": f"Block unlocked by {request.actor}. Will be re-evaluated in next planning cycle.",
    }


@router.delete("/{block_id}", summary="Delete a proposed or rejected block")
def delete_block(block_id: str, actor: str = Query(..., min_length=2)):
    """
    Remove a block from the registry.
    Only allowed for PROPOSED or REJECTED blocks — approved/active blocks cannot be deleted.
    """
    store = get_data_store()
    block = _get_block(store, block_id)

    if block.get("status") in ("APPROVED", "ACTIVE"):
        raise HTTPException(
            status_code=400,
            detail="Cannot delete an APPROVED or ACTIVE block. Reject it first."
        )

    del store["planned_blocks"][block_id]
    _audit(store, "DELETE", block_id, actor,
           {"status": block.get("status")}, None, "Block deleted from registry")

    return {"block_id": block_id, "deleted": True}
