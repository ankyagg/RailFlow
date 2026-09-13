"""
Solver API — triggers the CP-SAT weekly planner and returns the optimized plan.

Every run is persisted to planning_runs table with its full result snapshot
so the frontend can reload the last plan without re-running the solver.
"""

import logging
import uuid
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.data import get_data_store, refresh_resource_data
from app.auth.jwt_handler import get_current_user, require_system
from app.auth.models import User, UserRole
from app.db.database import SessionLocal
from app.db.sync import save_planning_run_to_db, get_latest_planning_run
from app.api.blocks import _persist_blocks
from app.domain.baseline import compare_plans, run_departmental_baseline
from app.domain.solver import SolverResult, prepare_solver_input, solve_weekly_plan
from app.schemas.block import PlannedBlock

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require_system("planner"))])


def _get_locked_blocks(store: dict) -> list:
    """Return all APPROVED/ACTIVE/locked blocks as PlannedBlock objects."""
    locked = []
    for block_dict in store.get("planned_blocks", {}).values():
        if block_dict.get("locked") or block_dict.get("status") in ("APPROVED", "ACTIVE"):
            try:
                locked.append(PlannedBlock(**block_dict))
            except Exception as e:
                logger.warning(f"[Solver] Could not parse locked block "
                               f"{block_dict.get('block_id')}: {e}")
    return locked


def _run_id() -> str:
    return f"RUN-{uuid.uuid4().hex[:12].upper()}"


@router.post("/", summary="Run CP-SAT weekly block planner")
def run_solver(
    planning_week_start: Optional[date] = Query(None),
    max_time_seconds: int = Query(30, ge=5, le=120),
    planning_days: int = Query(7, ge=7, le=30),
    trigger: str = Query("MANUAL", description="MANUAL | EVENT | REOPTIMIZE"),
    current_user: User = Depends(get_current_user),
):
    """
    Run the CP-SAT optimizer.
    - Approved/locked blocks are hard constraints — cannot be overwritten.
    - Every run is persisted to planning_runs with a full result snapshot.
    - GET /api/solve/latest returns the last persisted plan without re-running.
    """
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(
            status_code=403,
            detail="Only COA_TRAFFIC or ADMIN can run the block optimizer."
        )
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded.")
    refresh_resource_data(store)

    run_id   = _run_id()
    plan_id  = f"PLAN-{run_id}"
    started  = datetime.now(timezone.utc)
    trigger_val = trigger if isinstance(trigger, str) else getattr(trigger, "default", "MANUAL")

    # ── Persist a RUNNING record immediately ──────────────────────────────
    db = SessionLocal()
    try:
        save_planning_run_to_db(db, {
            "run_id":               run_id,
            "plan_id":              plan_id,
            "planning_horizon":     "WEEKLY" if planning_days <= 7 else "MONTHLY",
            "trigger":              trigger_val,
            "triggered_by":         current_user.display_name,
            "planning_week_start":  planning_week_start.isoformat() if planning_week_start else None,
            "planning_days":        planning_days,
            "started_at":           started.isoformat(),
            "status":               "RUNNING",
        })
    finally:
        db.close()

    # ── Solve ─────────────────────────────────────────────────────────────
    locked_blocks = _get_locked_blocks(store)
    if locked_blocks:
        logger.info(f"[Solver] {run_id}: protecting {len(locked_blocks)} locked blocks.")

    solver_input = prepare_solver_input(
        store,
        planning_week_start,
        locked_blocks=locked_blocks,
        planning_days=planning_days,
    )
    result: SolverResult = solve_weekly_plan(solver_input, max_time_seconds)
    completed = datetime.now(timezone.utc)
    wall_secs = (completed - started).total_seconds()

    # ── Generate recovery proposals for deferred tasks ────────────────────
    if result.unscheduled_tasks:
        try:
            from app.services.traffic_recovery import get_recovery_proposals_for_plan
            recovery_plans = get_recovery_proposals_for_plan(result, solver_input, store)
            result.recovery_proposals = [p.model_dump() for p in recovery_plans]
        except Exception as e:
            logger.warning(f"[Solver] {run_id}: failed to generate recovery proposals: {e}")

    result_dict = result.to_dict()
    result_dict["locked_blocks_protected"] = len(locked_blocks)
    result_dict["run_id"]  = run_id
    result_dict["plan_id"] = plan_id

    # ── Persist new blocks ────────────────────────────────────────────────
    persistence_error = None
    if result.planned_blocks:
        try:
            _persist_blocks(
                blocks=[b.model_dump() for b in result.planned_blocks],
                plan_id=plan_id,
                actor=f"CP-SAT ({current_user.display_name})",
            )
        except Exception as e:
            persistence_error = str(e)
            logger.error(f"[Solver] {run_id}: block persistence failed — {e}")

    # ── Update planning_runs with final result ────────────────────────────
    solver_status = getattr(result, "status", "FEASIBLE")
    # Map SolverResult status string to our enum
    status_map = {
        "OPTIMAL": "OPTIMAL", "FEASIBLE": "FEASIBLE",
        "INFEASIBLE": "INFEASIBLE", "TIMEOUT": "FEASIBLE",
        "FAILED": "FAILED",
    }
    db_status = status_map.get(str(solver_status).upper(), "FEASIBLE")
    if persistence_error:
        db_status = "FAILED"

    # Build a compact snapshot — strip movements to keep JSON small
    snapshot = {k: v for k, v in result_dict.items() if k != "movements"}

    db = SessionLocal()
    try:
        save_planning_run_to_db(db, {
            "run_id":                  run_id,
            "plan_id":                 plan_id,
            "planning_horizon":        "WEEKLY" if planning_days <= 7 else "MONTHLY",
            "trigger":                 trigger_val,
            "triggered_by":            current_user.display_name,
            "planning_week_start":     planning_week_start.isoformat() if planning_week_start else None,
            "planning_days":           planning_days,
            "started_at":              started.isoformat(),
            "completed_at":            completed.isoformat(),
            "status":                  db_status,
            "objective_value":         getattr(result, "objective_value", None),
            "tasks_considered":        len(solver_input.tasks) if hasattr(solver_input, "tasks") else 0,
            "tasks_scheduled":         getattr(result, "tasks_scheduled", len(result.planned_blocks)),
            "tasks_deferred":          getattr(result, "tasks_deferred", 0),
            "blocks_produced":         len(result.planned_blocks),
            "locked_blocks_protected": len(locked_blocks),
            "solver_wall_seconds":     wall_secs,
            "result_snapshot":         snapshot,
        })
    finally:
        db.close()

    if persistence_error:
        raise HTTPException(
            status_code=500,
            detail=f"Plan computed but block persistence failed: {persistence_error}",
        )

    return result_dict


@router.get("/latest", summary="Get the last persisted plan without re-running")
def get_latest_plan(current_user: User = Depends(get_current_user)):
    """
    Returns the most recent OPTIMAL/FEASIBLE plan from planning_runs.
    The frontend uses this on tab open/refresh instead of re-running the solver.
    Returns 404 if no plan has been run yet.
    """
    db = SessionLocal()
    try:
        run = get_latest_planning_run(db)
    finally:
        db.close()

    if not run:
        raise HTTPException(
            status_code=404,
            detail="No completed plan found. Run the optimizer first."
        )
    return run


@router.get("/schedule-document", summary="Download official Master Block Schedule Circular in DOCX format")
def download_schedule_document(
    run_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user)
):
    """
    Generate an authoritative Indian Railways Joint Multi-Departmental Block
    Sanction Bulletin in Word (.docx) format.
    """
    import io
    from fastapi.responses import StreamingResponse
    from app.services.schedule_document import generate_master_schedule_document
    from app.db.sync import get_latest_planning_run

    store = get_data_store()
    plan = None
    if run_id:
        db = SessionLocal()
        try:
            from app.db.models import PlanningRunModel
            rec = db.query(PlanningRunModel).filter_by(run_id=run_id).first()
            if rec and rec.result_snapshot:
                plan = rec.result_snapshot
        finally:
            db.close()

    if not plan:
        db = SessionLocal()
        try:
            latest_run = get_latest_planning_run(db)
            if latest_run:
                plan = latest_run
        finally:
            db.close()

    if not plan and "latest_plan" in store:
        plan = store["latest_plan"]

    if not plan:
        raise HTTPException(status_code=404, detail="No active plan found to export.")

    content = generate_master_schedule_document(plan)
    plan_id = plan.get("plan_id", "IR_Master_Schedule")
    filename = f"{plan_id}_Joint_Block_Sanction_Bulletin.docx"

    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )



@router.get("/history", summary="List all planning runs")
def list_planning_runs(
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
):
    """Return the N most recent planning runs (metadata only, no snapshot)."""
    from app.db.models import PlanningRunModel
    db = SessionLocal()
    try:
        records = (
            db.query(PlanningRunModel)
            .order_by(PlanningRunModel.started_at.desc())
            .limit(limit)
            .all()
        )
        return {
            "count": len(records),
            "runs": [
                {
                    "run_id":               r.run_id,
                    "plan_id":              r.plan_id,
                    "trigger":              r.trigger,
                    "triggered_by":         r.triggered_by,
                    "planning_horizon":     r.planning_horizon,
                    "planning_week_start":  r.planning_week_start.isoformat() if r.planning_week_start else None,
                    "started_at":           r.started_at.isoformat() if r.started_at else None,
                    "completed_at":         r.completed_at.isoformat() if r.completed_at else None,
                    "status":               r.status,
                    "blocks_produced":      r.blocks_produced,
                    "tasks_scheduled":      r.tasks_scheduled,
                    "locked_blocks_protected": r.locked_blocks_protected,
                    "solver_wall_seconds":  r.solver_wall_seconds,
                }
                for r in records
            ],
        }
    finally:
        db.close()


@router.post("/compare", summary="Compare CP-SAT vs Departmental Baseline")
def compare_with_baseline(
    planning_week_start: Optional[date] = Query(None),
    max_time_seconds: int = Query(30, ge=5, le=120),
    current_user: User = Depends(get_current_user),
):
    """Compare CP-SAT vs baseline. Requires ADMIN or COA_TRAFFIC."""
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(status_code=403, detail="Only COA_TRAFFIC or ADMIN can run comparisons.")
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded.")

    locked_blocks = _get_locked_blocks(store)
    solver_input  = prepare_solver_input(store, planning_week_start, locked_blocks=locked_blocks)
    cpsat_result  = solve_weekly_plan(solver_input, max_time_seconds)
    baseline      = run_departmental_baseline(solver_input)
    comparison    = compare_plans(baseline, cpsat_result)

    return {
        "comparison":   comparison,
        "cpsat_plan":   cpsat_result.to_dict(),
        "locked_blocks_protected": len(locked_blocks),
        "baseline_summary": {
            "total_blocks":              baseline.total_blocks_count,
            "tasks_scheduled":           baseline.tasks_scheduled,
            "total_possession_minutes":  baseline.total_possession_minutes,
            "total_train_conflict_cost": baseline.total_train_conflict_cost,
        },
    }


@router.get("/status", summary="Check solver availability")
def solver_status():
    """Check that CP-SAT and RL solvers are available."""
    try:
        from ortools.sat.python import cp_model
        m = cp_model.CpModel()
        m.new_bool_var("test")
        cp_model.CpSolver().solve(m)
        cpsat_ok = True
    except Exception:
        cpsat_ok = False

    active_rl = None
    try:
        from app.ml.model_registry import model_registry
        active_rl = model_registry.get_active_model()
    except Exception:
        pass

    return {
        "status": "ok" if cpsat_ok else "degraded",
        "solver": "Google OR-Tools CP-SAT + RL MaskablePPO",
        "version": "9.10",
        "cpsat_available": cpsat_ok,
        "rl_active_model": active_rl.to_dict() if active_rl else None,
    }


# ── RL Scheduler Endpoints ────────────────────────────────────────────────

@router.post("/rl", summary="Run RL-based primary block planner")
def run_rl_solver_endpoint(
    planning_week_start: Optional[date] = Query(None),
    planning_days: int = Query(7, ge=7, le=30),
    max_tasks: int = Query(50, ge=5, le=200),
    max_windows: int = Query(50, ge=5, le=200),
    fallback_to_cpsat: bool = Query(True, description="Fallback to CP-SAT if RL solution is invalid"),
    current_user: User = Depends(get_current_user),
):
    """
    Executes the RL-based block scheduler.
    This is the PRIMARY operational scheduler during normal runtime.
    """
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(
            status_code=403,
            detail="Only COA_TRAFFIC or ADMIN can run the block optimizer.",
        )
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded.")
    refresh_resource_data(store)

    from app.services.rl_scheduling_service import solve_with_rl_service
    return solve_with_rl_service(
        store=store,
        planning_week_start=planning_week_start,
        planning_days=planning_days,
        trigger="MANUAL_RL",
        triggered_by=current_user.display_name,
        max_tasks=max_tasks,
        max_windows=max_windows,
        fallback_to_cpsat=fallback_to_cpsat,
    )


@router.post("/compare-rl", summary="Three-way evaluation: RL vs CP-SAT vs Baseline")
def compare_rl_cpsat_endpoint(
    planning_week_start: Optional[date] = Query(None),
    planning_days: int = Query(7, ge=7, le=30),
    current_user: User = Depends(get_current_user),
):
    """
    Runs head-to-head evaluation across Baseline, CP-SAT, and RL on current scenario.
    """
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(status_code=403, detail="Only COA_TRAFFIC or ADMIN can run comparisons.")
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded.")

    from app.services.rl_scheduling_service import compare_rl_cpsat_service
    return compare_rl_cpsat_service(
        store=store,
        planning_week_start=planning_week_start,
        planning_days=planning_days,
    )


@router.get("/rl/models", summary="List registered RL model versions")
def list_rl_models_endpoint(current_user: User = Depends(get_current_user)):
    """Lists all trained checkpoints in the RL model registry."""
    from app.ml.model_registry import model_registry
    return {"models": [m.to_dict() for m in model_registry.list_models()]}


@router.post("/rl/models/{model_id}/activate", summary="Set active RL model")
def activate_rl_model_endpoint(
    model_id: str,
    current_user: User = Depends(get_current_user),
):
    """Sets the designated model version for runtime inference."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only ADMIN can activate models.")
    from app.ml.model_registry import model_registry
    success = model_registry.set_active_model(model_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Model {model_id} not found in registry.")
    return {"status": "activated", "model_id": model_id}


@router.post("/rl/train", summary="Trigger RL training pipeline")
def trigger_rl_train_endpoint(
    stage: str = Query("both", description="bc | rl | both"),
    num_scenarios: int = Query(10, ge=1, le=20),
    bc_epochs: int = Query(5, ge=1, le=50),
    ppo_timesteps: int = Query(10000, ge=100, le=50000),
    current_user: User = Depends(get_current_user),
):
    """Runs the Behavior Cloning and/or MaskablePPO training pipeline."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only ADMIN can trigger model training.")
    from app.ml.training import run_training_pipeline
    results = run_training_pipeline(
        stage=stage,
        num_scenarios=num_scenarios,
        bc_epochs=bc_epochs,
        ppo_timesteps=ppo_timesteps,
    )
    return {"status": "success", "results": results}
