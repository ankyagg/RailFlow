"""Endpoints for formal human approval of block requests."""

from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.data import get_data_store
from app.auth.jwt_handler import get_current_user, require_system
from app.auth.models import User, UserRole
from app.db.database import SessionLocal
from app.db.sync import save_assessment_to_db, save_audit_log_to_db
from app.schemas.approval import ApprovalDecisionRequest, BlockApprovalRequest, BlockAssessment
from app.services.block_approval import assess_block_request, generate_approval_document

import uuid

router = APIRouter(dependencies=[Depends(require_system("planner"))])


def _get_assessment(assessment_id: str):
    """Return assessment from memory, or raise 404."""
    store = get_data_store()
    assessment = store.get("block_approval_assessments", {}).get(assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found. It may have been lost after a server restart — please re-assess the block.")
    return store, assessment


@router.post("/assess", summary="Calculate affected trains for a proposed block")
def assess(request: BlockApprovalRequest, current_user: User = Depends(get_current_user)):
    """Traffic impact assessment. All authenticated users can assess."""
    try:
        assessment = assess_block_request(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    store = get_data_store()

    # Persist to memory
    store.setdefault("block_approval_assessments", {})[assessment.assessment_id] = assessment

    # Persist to DB so it survives restarts
    db = SessionLocal()
    try:
        save_assessment_to_db(db, assessment)

        audit_entry = {
            "audit_id":    f"AUD-{uuid.uuid4().hex[:10].upper()}",
            "timestamp":   datetime.now().isoformat(),
            "entity_type": "BlockApprovalAssessment",
            "entity_id":   assessment.assessment_id,
            "action":      "ASSESS",
            "actor":       request.prepared_by,
            "reason":      "System-calculated traffic assessment",
            "before":      None,
            "after":       {"assessment_id": assessment.assessment_id, "status": assessment.status},
        }
        store.setdefault("block_approval_audits", []).append(audit_entry)
        save_audit_log_to_db(db, audit_entry)
    finally:
        db.close()

    return assessment.model_dump()


@router.get("/assessments", summary="List all persisted block approval assessments")
def list_assessments(current_user: User = Depends(get_current_user)):
    """Returns all assessments from memory (backed by DB on restart)."""
    store = get_data_store()
    assessments = store.get("block_approval_assessments", {})
    return {
        "count": len(assessments),
        "assessments": [a.model_dump() for a in assessments.values()],
    }


@router.get("/{assessment_id}", summary="Get a single assessment by ID")
def get_assessment(assessment_id: str, current_user: User = Depends(get_current_user)):
    _, assessment = _get_assessment(assessment_id)
    return assessment.model_dump()


@router.post("/{assessment_id}/document", summary="Generate formal approval DOCX")
def document(assessment_id: str, current_user: User = Depends(get_current_user)):
    _, assessment = _get_assessment(assessment_id)
    if assessment.validation_status != "VALID":
        raise HTTPException(status_code=422, detail="Assessment requires review before document generation")
    content = generate_approval_document(assessment)
    filename = f"{assessment.request.block_id}_approval_rev{assessment.revision_no}.docx"
    return StreamingResponse(
        iter([content]),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{assessment_id}/decision", summary="Record the human inspector decision")
def decision(
    assessment_id: str,
    request: ApprovalDecisionRequest,
    current_user: User = Depends(get_current_user),
):
    """Record approval decision. Only COA_TRAFFIC or ADMIN."""
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(
            status_code=403,
            detail="Only COA_TRAFFIC or ADMIN can record approval decisions.",
        )

    store, assessment = _get_assessment(assessment_id)

    # Update in memory
    assessment.status = request.decision
    assessment.decision = {
        "decision":              request.decision,
        "inspector":             request.inspector,
        "reason_or_conditions":  request.reason_or_conditions,
        "timestamp":             datetime.now().isoformat(),
    }

    # Persist decision to DB
    db = SessionLocal()
    try:
        save_assessment_to_db(db, assessment)

        audit_entry = {
            "audit_id":    f"AUD-{uuid.uuid4().hex[:10].upper()}",
            "timestamp":   assessment.decision["timestamp"],
            "entity_type": "BlockApprovalAssessment",
            "entity_id":   assessment_id,
            "action":      request.decision,
            "actor":       request.inspector,
            "reason":      request.reason_or_conditions,
            "before":      {"status": "PENDING"},
            "after":       {"status": request.decision, "inspector": request.inspector},
        }
        store.setdefault("block_approval_audits", []).append(audit_entry)
        save_audit_log_to_db(db, audit_entry)
    finally:
        db.close()

    return assessment.model_dump()
