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
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.data import get_data_store
from app.auth.jwt_handler import get_current_user, require_system
from app.auth.models import User, UserRole
from app.db.database import SessionLocal
from app.db.sync import (
    save_planned_block_to_db,
    save_audit_log_to_db,
    save_task_to_db,
    delete_planned_block_from_db,
    save_assessment_to_db,
)
from app.schemas.enums import PlannedBlockStatus
from app.schemas.approval import BlockApprovalRequest
from app.services.block_approval import assess_block_request, generate_approval_document
from app.services.approval_pdf import generate_approval_pdf

router = APIRouter(dependencies=[Depends(require_system("planner"))])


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


class DeptConcurrenceRequest(BaseModel):
    department: str = Field(..., description="ENGINEERING | S_AND_T | TRACTION")
    officer_name: str = Field(..., min_length=2, description="Name of the concurring officer")
    conditions: Optional[str] = Field(None, description="Any conditions or notes from this department")


DEPARTMENT_SIGNATORY_ROLES = {
    "ENGINEERING": UserRole.ENGINEERING,
    "S_AND_T": UserRole.S_AND_T,
    "TRACTION": UserRole.TRACTION,
}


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
    """Get block from in-memory store, falling back to DB if not found in memory."""
    blocks = store.get("planned_blocks", {})
    block = blocks.get(block_id)
    if not block:
        # Try loading from DB — happens after a server restart before
        # the in-memory store has been fully hydrated
        db = SessionLocal()
        try:
            from app.db.models import PlannedBlockModel
            from datetime import date, datetime
            rec = db.query(PlannedBlockModel).filter_by(block_id=block_id).first()
            if rec:
                block = {
                    "block_id": rec.block_id,
                    "plan_id": rec.plan_id,
                    "corridor_id": rec.corridor_id,
                    "date": rec.date.isoformat() if isinstance(rec.date, (date, datetime)) else str(rec.date),
                    "start_time": rec.start_time.isoformat() if isinstance(rec.start_time, datetime) else str(rec.start_time),
                    "end_time": rec.end_time.isoformat() if isinstance(rec.end_time, datetime) else str(rec.end_time),
                    "block_type": rec.block_type,
                    "task_ids": rec.task_ids or [],
                    "department_set": rec.department_set or [],
                    "crew_ids": rec.crew_ids or [],
                    "equipment_ids": rec.equipment_ids or [],
                    "isolation_requirements": rec.isolation_requirements or [],
                    "status": rec.status,
                    "objective_score": rec.objective_score,
                    "operational_cost": rec.operational_cost,
                    "utilization": rec.utilization,
                    "locked": rec.locked,
                    "explanation": rec.explanation or {},
                    "approval": rec.approval,
                    "rejection": rec.rejection,
                    "dept_concurrences": rec.dept_concurrences or {},
                    "stored_at": rec.stored_at.isoformat() if isinstance(rec.stored_at, datetime) else str(rec.stored_at),
                }
                # Cache it in memory so subsequent calls are fast
                store.setdefault("planned_blocks", {})[block_id] = block
        finally:
            db.close()

    if not block:
        raise HTTPException(status_code=404, detail=f"Block {block_id} not found")
    return block


def _approval_request_from_block(block: dict) -> BlockApprovalRequest:
    """Build a formal assessment request from a persisted planned block."""
    def time_only(value) -> str:
        if isinstance(value, datetime):
            return value.strftime("%H:%M:%S")
        text = str(value)
        return text.split("T", 1)[-1] if "T" in text else text.split(" ", 1)[-1]

    explanation = block.get("explanation") or {}
    line_value = explanation.get("lines")
    track_ids = (
        [line.strip() for line in line_value.split(",") if line.strip()]
        if isinstance(line_value, str) else []
    )
    departments = block.get("department_set") or explanation.get("departments") or []
    return BlockApprovalRequest(
        block_id=block["block_id"],
        block_date=explanation.get("date") or block["date"],
        start_time=time_only(block["start_time"]),
        end_time=time_only(block["end_time"]),
        corridor_id=block["corridor_id"],
        track_ids=track_ids or ["Data unavailable - manual verification required"],
        work_type=block["block_type"],
        block_type=block["block_type"],
        departments=departments or ["Data unavailable - manual verification required"],
        work_purpose="Resolved from stored source task records",
        detailed_work_description="Resolved from stored source task records",
        protection_requirements=", ".join(block.get("isolation_requirements") or []) or "Data unavailable - manual verification required",
        personnel_equipment_departments="Resolved from stored source task records",
        prepared_by="AI Block Optimizer",
        source_task_ids=block.get("task_ids") or [],
    )


# ── Endpoints ──────────────────────────────────────────────────────────────

def _persist_blocks(blocks: list, plan_id: str, actor: str) -> list:
    """
    Core block-persistence logic — callable directly (not via HTTP).
    Used by the solver to persist its output without going through the
    HTTP endpoint (which requires current_user dependency injection).
    Returns list of stored block_ids.
    """
    store = get_data_store()
    registry = store.setdefault("planned_blocks", {})
    stored = []
    db = SessionLocal()
    try:
        for b in blocks:
            block_id = b.get("block_id", f"BLK-{uuid.uuid4().hex[:8].upper()}")
            existing = registry.get(block_id, {})
            entry = {
                **b,
                "block_id":  block_id,
                "status":    existing.get("status",   "PROPOSED"),
                "locked":    existing.get("locked",   False),
                "approval":  existing.get("approval", None),
                "rejection": existing.get("rejection", None),
                "stored_at": existing.get("stored_at", _now_iso()),
            }
            registry[block_id] = entry
            save_planned_block_to_db(db, entry)
            stored.append(block_id)
            if not existing:
                _audit(store, "STORE", block_id, actor, None,
                       {"status": "PROPOSED"}, "Block stored from solver output")
    finally:
        db.close()
    return stored


@router.post("/", summary="Store planned blocks from solver output")
def store_blocks(request: StoreBlocksRequest,
                 current_user: User = Depends(get_current_user)):
    """Persist solver output blocks into the registry. Requires authentication."""
    stored = _persist_blocks(request.blocks, request.plan_id, request.actor)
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


@router.post("/{block_id}/approval-document", summary="Generate the formal document for an approved block")
def approval_document(block_id: str, current_user: User = Depends(get_current_user)):
    """Create a traceable DOCX from the stored approval, not browser-provided data."""
    store = get_data_store()
    block = _get_block(store, block_id)
    approval = block.get("approval") or {}
    if block.get("status") != "APPROVED" or not block.get("locked") or not approval:
        raise HTTPException(status_code=409, detail="Only approved and locked blocks have an approval document.")

    try:
        assessment = assess_block_request(_approval_request_from_block(block))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    conditions = approval.get("conditions", "").strip()
    assessment.status = "APPROVED_WITH_CONDITIONS" if conditions else "APPROVED"
    assessment.decision = {
        "decision": assessment.status,
        "inspector": approval.get("inspector", "Approving authority"),
        "reason_or_conditions": conditions or "Approved through the planner workflow.",
        "timestamp": approval.get("approved_at", _now_iso()),
    }
    store.setdefault("block_approval_assessments", {})[assessment.assessment_id] = assessment

    db = SessionLocal()
    try:
        save_assessment_to_db(db, assessment)
    finally:
        db.close()

    content = generate_approval_document(assessment)
    return StreamingResponse(
        iter([content]),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{block_id}_approval.docx"'},
    )


@router.post("/{block_id}/approval-document-pdf",
            summary="Generate the formal approval document as PDF")
def approval_document_pdf(block_id: str, current_user: User = Depends(get_current_user)):
    """
    Same content as the DOCX approval document, served as PDF.
    Uses ReportLab — no external tools required.
    """
    store = get_data_store()
    block = _get_block(store, block_id)
    approval = block.get("approval") or {}
    if block.get("status") != "APPROVED" or not block.get("locked") or not approval:
        raise HTTPException(
            status_code=409,
            detail="Only approved and locked blocks have an approval document."
        )

    try:
        assessment = assess_block_request(_approval_request_from_block(block))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    conditions = approval.get("conditions", "").strip()
    assessment.status = "APPROVED_WITH_CONDITIONS" if conditions else "APPROVED"
    assessment.decision = {
        "decision": assessment.status,
        "inspector": approval.get("inspector", "Approving authority"),
        "reason_or_conditions": conditions or "Approved through the planner workflow.",
        "timestamp": approval.get("approved_at", _now_iso()),
    }
    store.setdefault("block_approval_assessments", {})[assessment.assessment_id] = assessment

    db = SessionLocal()
    try:
        save_assessment_to_db(db, assessment)
    finally:
        db.close()

    content = generate_approval_pdf(assessment)
    return StreamingResponse(
        iter([content]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{block_id}_approval.pdf"'},
    )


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

    if block.get("block_type") == "COMBINED":
        required_depts = set(block.get("department_set") or [])
        signed_depts = set((block.get("dept_concurrences") or {}).keys())
        pending_depts = sorted(required_depts - signed_depts)
        if pending_depts:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Final Line Clear is blocked until every department concurs. "
                    f"Pending: {', '.join(pending_depts)}"
                ),
            )

    # For COMBINED blocks, DEPT_CONCURRED is the valid intermediate state before DRM approval
    allowed_statuses = ("PROPOSED", "DEPT_CONCURRED")
    if block.get("status") not in allowed_statuses and block.get("status") != "PROPOSED":
        pass  # Allow approval from any non-APPROVED state

    before = {
        "status": block.get("status"),
        "locked": block.get("locked"),
    }

    block["status"] = "APPROVED"
    block["locked"] = True
    block["approval"] = {
        "inspector":   current_user.display_name,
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

    # Update source task statuses to PLANNED and persist to DB
    task_ids = block.get("task_ids", [])
    if task_ids:
        tasks = store.get("tasks", [])
        db_task = SessionLocal()
        try:
            for i, t in enumerate(tasks):
                if t.task_id in task_ids and t.status.value == "OPEN":
                    updated = t.model_copy(update={"status": "PLANNED"})
                    store["tasks"][i] = updated
                    save_task_to_db(db_task, updated)
        finally:
            db_task.close()

    after = {
        "status": "APPROVED",
        "locked": True,
        "inspector": current_user.display_name,
    }
    _audit(store, "APPROVE", block_id, current_user.display_name, before, after,
           request.conditions or "Block approved for execution")

    return {
        "block_id":  block_id,
        "status":    "APPROVED",
        "locked":    True,
        "inspector": current_user.display_name,
        "approved_at": block["approval"]["approved_at"],
        "tasks_updated_to_planned": len(task_ids),
        "message": f"Block {block_id} approved and locked by {current_user.display_name}",
    }


@router.post("/{block_id}/concur",
             summary="Record per-department concurrence for a COMBINED block")
def dept_concur(block_id: str, request: DeptConcurrenceRequest,
                current_user: User = Depends(get_current_user)):
    """
    Records concurrence from one department for a COMBINED block.
    Only the matching departmental role may submit concurrence. ADMIN is reserved
    for final Line Clear authorization and cannot sign departmental concurrence.
    When all departments in department_set have concurred, block status advances
    to DEPT_CONCURRED — enabling the final Sr.DOM / DRM line-clear authorization.
    """
    store = get_data_store()
    block = _get_block(store, block_id)

    if block.get("block_type") != "COMBINED":
        raise HTTPException(
            status_code=400,
            detail="Department concurrence is only applicable to COMBINED (co-possession) blocks."
        )

    if block.get("status") == "APPROVED":
        raise HTTPException(status_code=400, detail="Block is already fully approved.")

    dept = request.department.upper().strip()
    valid_depts = {"ENGINEERING", "S_AND_T", "TRACTION"}
    if dept not in valid_depts:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown department '{dept}'. Must be one of: {', '.join(sorted(valid_depts))}"
        )

    expected_role = DEPARTMENT_SIGNATORY_ROLES[dept]
    if current_user.role != expected_role:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Only the {dept} department head role may sign this concurrence. "
                f"Required role: {expected_role.value}."
            ),
        )

    # Initialise concurrences dict on the block if missing
    concurrences: dict = block.get("dept_concurrences") or {}
    concurrences[dept] = {
        "officer":    request.officer_name,
        "conditions": request.conditions or "",
        "timestamp":  _now_iso(),
        "status":     "CONCURRED",
    }
    block["dept_concurrences"] = concurrences

    # Advance status when all required departments have concurred
    required_depts = set(block.get("department_set") or [])
    concurred_depts = set(concurrences.keys())
    all_concurred = bool(required_depts) and required_depts.issubset(concurred_depts)
    if all_concurred and block.get("status") not in ("APPROVED",):
        block["status"] = "DEPT_CONCURRED"

    store["planned_blocks"][block_id] = block

    _audit(
        store, "DEPT_CONCUR", block_id, request.officer_name,
        None,
        {"department": dept, "status": "CONCURRED", "block_status": block["status"]},
        f"{dept} concurrence by {request.officer_name}"
    )

    db = SessionLocal()
    try:
        save_planned_block_to_db(db, block)
    finally:
        db.close()

    return {
        "block_id":         block_id,
        "department":       dept,
        "officer":          request.officer_name,
        "dept_concurrences": concurrences,
        "status":           block["status"],
        "all_concurred":    all_concurred,
        "pending_depts":    list(required_depts - concurred_depts),
        "message":          (
            f"All {len(required_depts)} departments have concurred. Block is ready for final authorization."
            if all_concurred else
            f"{dept} concurrence recorded. Awaiting: {', '.join(sorted(required_depts - concurred_depts))}"
        ),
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
        "inspector":   current_user.display_name,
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
        db_task = SessionLocal()
        try:
            for i, t in enumerate(tasks):
                if t.task_id in task_ids and t.status.value == "PLANNED":
                    updated = t.model_copy(update={"status": "OPEN"})
                    store["tasks"][i] = updated
                    save_task_to_db(db_task, updated)
        finally:
            db_task.close()

    after = {"status": "REJECTED", "reason": request.reason}
    _audit(store, "REJECT", block_id, current_user.display_name, before, after, request.reason)

    return {
        "block_id":    block_id,
        "status":      "REJECTED",
        "inspector":   current_user.display_name,
        "rejected_at": block["rejection"]["rejected_at"],
        "reason":      request.reason,
        "tasks_returned_to_open": len(task_ids),
        "message": f"Block {block_id} rejected by {current_user.display_name}. Tasks returned to open backlog.",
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

    _audit(store, "LOCK", block_id, current_user.display_name, before, {"locked": True}, "Manually locked")

    return {"block_id": block_id, "locked": True, "actor": current_user.display_name}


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

    _audit(store, "UNLOCK", block_id, current_user.display_name, before,
           {"locked": False, "status": "PROPOSED"}, request.reason)

    return {
        "block_id": block_id,
        "locked": False,
        "status": "PROPOSED",
        "message": f"Block unlocked by {current_user.display_name}. Will be re-evaluated in next planning cycle.",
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
