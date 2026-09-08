"""Endpoints for formal human approval of block requests."""

from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.data import get_data_store
from app.auth.jwt_handler import get_current_user
from app.auth.models import User, UserRole
from app.schemas.approval import ApprovalDecisionRequest, BlockApprovalRequest
from app.services.block_approval import assess_block_request, generate_approval_document

router = APIRouter()


@router.post("/assess", summary="Calculate affected trains for a proposed block")
def assess(request: BlockApprovalRequest, current_user: User = Depends(get_current_user)):
    """Traffic impact assessment. All authenticated users can assess."""
    try:
        assessment = assess_block_request(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store = get_data_store()
    store.setdefault("block_approval_assessments", {})[assessment.assessment_id] = assessment
    store.setdefault("block_approval_audits", []).append({"timestamp": datetime.now().isoformat(), "actor": request.prepared_by, "action": "ASSESS", "entity_id": assessment.assessment_id, "reason": "System-calculated traffic assessment"})
    return assessment.model_dump()


@router.post("/{assessment_id}/document", summary="Generate formal approval DOCX")
def document(assessment_id: str, current_user: User = Depends(get_current_user)):
    assessment = get_data_store().get("block_approval_assessments", {}).get(assessment_id)
    if not assessment: raise HTTPException(status_code=404, detail="Assessment snapshot not found")
    if assessment.validation_status != "VALID": raise HTTPException(status_code=422, detail="Assessment requires review before document generation")
    content = generate_approval_document(assessment)
    filename = f"{assessment.request.block_id}_approval_rev{assessment.revision_no}.docx"
    return StreamingResponse(iter([content]), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/{assessment_id}/decision", summary="Record the human inspector decision")
def decision(assessment_id: str, request: ApprovalDecisionRequest,
             current_user: User = Depends(get_current_user)):
    """Record approval decision. Only COA_TRAFFIC or ADMIN."""
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(
            status_code=403,
            detail="Only COA_TRAFFIC or ADMIN can record approval decisions."
        )
    store = get_data_store(); assessment = store.get("block_approval_assessments", {}).get(assessment_id)
    if not assessment: raise HTTPException(status_code=404, detail="Assessment snapshot not found")
    assessment.status = request.decision; assessment.decision = {"decision": request.decision, "inspector": request.inspector, "reason_or_conditions": request.reason_or_conditions, "timestamp": datetime.now().isoformat()}
    store.setdefault("block_approval_audits", []).append({"timestamp": assessment.decision["timestamp"], "actor": request.inspector, "action": request.decision, "entity_id": assessment_id, "reason": request.reason_or_conditions})
    return assessment.model_dump()
