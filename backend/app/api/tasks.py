"""
Tasks API — retrieve, filter, and score maintenance tasks.
"""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.data import get_data_store
from app.auth.jwt_handler import get_current_user
from app.auth.models import User, UserRole
from app.domain.priority import compute_priority, score_all_tasks
from app.schemas.enums import BlockType, Department, Severity, SourceSystem
from app.schemas.task import CreateTaskRequest, MaintenanceTask

router = APIRouter(dependencies=[Depends(get_current_user)])


def _visible_department(current_user: User) -> Optional[Department]:
    """Return the maintenance department visible to a non-admin user."""
    if current_user.role == UserRole.ADMIN:
        return None
    role_departments = {
        UserRole.ENGINEERING: Department.ENGINEERING,
        UserRole.S_AND_T: Department.S_AND_T,
        UserRole.TRACTION: Department.TRACTION,
    }
    return role_departments.get(current_user.role)


@router.get("/", summary="List all maintenance tasks with optional filters")
def list_tasks(
    department: Optional[Department] = Query(None, description="Filter by department"),
    severity: Optional[Severity] = Query(None, description="Filter by severity"),
    safety_critical: Optional[bool] = Query(None, description="Filter safety-critical only"),
    corridor_id: Optional[str] = Query(None, description="Filter by corridor"),
    scored: bool = Query(False, description="If true, return tasks sorted by priority score"),
    current_user: User = Depends(get_current_user),
):
    """
    List maintenance tasks from the in-memory store.

    Supports filtering by department (ENGINEERING, S_AND_T, TRACTION),
    severity, safety criticality, and corridor. Set scored=true to
    compute and sort by priority score.
    """
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded. Call POST /api/data/generate first.")

    tasks = store.get("tasks", [])
    visible_department = _visible_department(current_user)
    if visible_department:
        tasks = [t for t in tasks if t.department == visible_department]
    assets = store.get("assets", [])

    # Apply filters
    if department:
        tasks = [t for t in tasks if t.department == department]
    if severity:
        tasks = [t for t in tasks if t.severity == severity]
    if safety_critical is not None:
        tasks = [t for t in tasks if t.safety_critical == safety_critical]
    if corridor_id:
        tasks = [t for t in tasks if t.corridor_id == corridor_id]

    # Score if requested
    if scored:
        tasks = score_all_tasks(tasks, assets)

    return {
        "count": len(tasks),
        "tasks": [t.model_dump() for t in tasks],
    }


@router.get("/summary/by-department", summary="Task count summary by department")
def task_summary(current_user: User = Depends(get_current_user)):
    """Return task counts grouped by department and severity."""
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded.")

    tasks = store.get("tasks", [])
    visible_department = _visible_department(current_user)
    if visible_department:
        tasks = [t for t in tasks if t.department == visible_department]
    summary = {}
    for dept in Department:
        if visible_department and dept != visible_department:
            continue
        dept_tasks = [t for t in tasks if t.department == dept]
        severity_counts = {}
        for sev in Severity:
            severity_counts[sev.value] = len([t for t in dept_tasks if t.severity == sev])
        summary[dept.value] = {
            "total": len(dept_tasks),
            "safety_critical": len([t for t in dept_tasks if t.safety_critical]),
            "critical_overdue": len([t for t in dept_tasks if getattr(t, 'overdue_days', 0) > 7 and getattr(t, 'severity', None) == Severity.HIGH]),
            "by_severity": severity_counts,
        }
    return summary


@router.get("/{task_id}", summary="Get a single task with priority breakdown")
def get_task(task_id: str, current_user: User = Depends(get_current_user)):
    """Get a single task by ID with full priority factor breakdown."""
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded.")

    tasks = store.get("tasks", [])
    visible_department = _visible_department(current_user)
    if visible_department:
        tasks = [t for t in tasks if t.department == visible_department]
    assets = store.get("assets", [])
    asset_map = {a.asset_id: a for a in assets}

    task = next((t for t in tasks if t.task_id == task_id), None)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")

    asset = asset_map.get(task.asset_id)
    priority_result = compute_priority(task, asset)

    return {
        "task": task.model_dump(),
        "priority": priority_result,
    }


@router.post("/", summary="Submit a new field defect / maintenance demand")
def create_task(req: CreateTaskRequest, current_user: User = Depends(get_current_user)):
    """
    Field engineers submit defects for their own department.
    ENGINEERING can only submit to TMS, S_AND_T to SMMS, TRACTION to TDMS.
    ADMIN can submit to any department.
    """
    # Role-based department check
    dept_role_map = {
        Department.ENGINEERING: UserRole.ENGINEERING,
        Department.S_AND_T:     UserRole.S_AND_T,
        Department.TRACTION:    UserRole.TRACTION,
    }
    required_role = dept_role_map.get(req.department)
    if current_user.role != UserRole.ADMIN and current_user.role != required_role:
        raise HTTPException(
            status_code=403,
            detail=f"Role '{current_user.role}' cannot submit tasks to {req.department.value}. "
                   f"Required: {required_role.value} or ADMIN."
        )
    store = get_data_store()
    if not store or "tasks" not in store:
        # Initialize store if not loaded
        from app.generators.seed_generator import SeedGenerator
        gen = SeedGenerator(seed=42)
        import app.api.data as data_module
        data_module._data_store = gen.generate_all()
        store = data_module._data_store

    dept_prefixes = {
        Department.ENGINEERING: ("TMS", SourceSystem.TMS, "P.Way Gang", BlockType.TRACK),
        Department.S_AND_T: ("SMMS", SourceSystem.SMMS, "S&T Technician", BlockType.SIGNAL),
        Department.TRACTION: ("TDMS", SourceSystem.TDMS, "OHE Lineman", BlockType.OHE),
    }
    prefix, source_sys, default_crew, default_block = dept_prefixes[req.department]

    existing_tasks = [t for t in store.get("tasks", []) if t.department == req.department]
    new_idx = len(existing_tasks) + 1
    task_id = f"{prefix}-{new_idx:05d}"
    record_id = f"{prefix}-FLD-{new_idx:05d}"
    asset_id = req.asset_id or f"AST-{prefix[:3]}-{new_idx:04d}"

    crew_type = req.required_crew_type or default_crew
    block_type = req.required_block_type or default_block

    # Format railway location summary string if not provided
    loc_desc = req.location_description
    if not loc_desc:
        loc_parts = []
        if req.zone: loc_parts.append(f"Zone: {req.zone}")
        if req.division: loc_parts.append(f"Div: {req.division}")
        if req.section: loc_parts.append(f"Sec: {req.section}")
        if req.line: loc_parts.append(req.line)
        if req.km_chainage: loc_parts.append(f"KM {req.km_chainage}")
        loc_desc = " | ".join(loc_parts) if loc_parts else f"KM Offset on {req.corridor_id}"

    new_task = MaintenanceTask(
        task_id=task_id,
        source_system=source_sys,
        source_record_id=record_id,
        department=req.department,
        asset_id=asset_id,
        corridor_id=req.corridor_id,
        defect_type=req.defect_type,
        severity=req.severity,
        safety_critical=req.safety_critical,
        detected_at=datetime.now(),
        due_at=None,
        overdue_days=0,
        failure_risk=None,
        operational_impact=req.operational_impact,
        estimated_work_minutes=req.estimated_work_minutes,
        setup_minutes=req.setup_minutes,
        clearance_minutes=req.clearance_minutes,
        required_block_type=block_type,
        track_occupation_required=req.track_occupation_required,
        signal_disconnection_required=req.signal_disconnection_required or (req.department == Department.S_AND_T),
        power_isolation_required=req.power_isolation_required or (req.department == Department.TRACTION),
        required_crew_type=crew_type,
        required_crew_count=req.required_crew_count,
        required_equipment_ids=[],
        dependency_ids=[],
        status="OPEN",
        # Location
        zone=req.zone,
        division=req.division,
        section=req.section or req.corridor_id,
        line=req.line,
        km_chainage=req.km_chainage,
        latitude=req.latitude,
        longitude=req.longitude,
        location_description=loc_desc,
        from_station=req.from_station,
        to_station=req.to_station,
        # Requested block window
        requested_date=req.requested_date,
        block_start_time=req.block_start_time,
        block_end_time=req.block_end_time,
        # Risk assessment
        risk_likelihood=req.risk_likelihood,
        risk_severity_level=req.risk_severity_level,
        risk_mitigation=req.risk_mitigation,
        risk_owner=req.risk_owner,
        # Alternatives
        alternative_arrangements=req.alternative_arrangements,
    )

    # Compute immediate priority
    assets = store.get("assets", [])
    matching_asset = next((a for a in assets if a.asset_id == asset_id), None)
    priority_result = compute_priority(new_task, matching_asset)
    new_task = new_task.model_copy(update={"priority_score": priority_result["priority_score"]})

    # Prepend to data store
    store["tasks"].insert(0, new_task)

    # Persist directly into database (maintenance_tasks table & departmental view)
    from app.db.database import SessionLocal
    from app.db.sync import save_task_to_db
    db = SessionLocal()
    try:
        save_task_to_db(db, new_task)
    finally:
        db.close()

    return {
        "status": "created",
        "task": new_task.model_dump(),
        "priority": priority_result,
        "message": f"Successfully registered {task_id} into {source_sys.value} backlog",
    }
