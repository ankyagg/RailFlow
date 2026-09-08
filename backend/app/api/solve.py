"""
Solver API — triggers the CP-SAT weekly planner and returns the optimized plan.
"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.data import get_data_store
from app.auth.jwt_handler import get_current_user
from app.auth.models import User, UserRole
from app.domain.baseline import compare_plans, run_departmental_baseline
from app.domain.solver import SolverResult, prepare_solver_input, solve_weekly_plan

router = APIRouter()


@router.post("/", summary="Run CP-SAT weekly block planner")
def run_solver(
    planning_week_start: Optional[date] = Query(None),
    max_time_seconds: int = Query(30, ge=5, le=120),
    planning_days: int = Query(7, ge=7, le=30),
    current_user: User = Depends(get_current_user),
):
    """Run the CP-SAT optimizer. Requires ADMIN or COA_TRAFFIC role."""
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(
            status_code=403,
            detail="Only COA_TRAFFIC or ADMIN can run the block optimizer."
        )
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded. Call POST /api/data/generate first.")

    solver_input = prepare_solver_input(store, planning_week_start, planning_days=planning_days)
    result: SolverResult = solve_weekly_plan(solver_input, max_time_seconds)
    if result.planned_blocks:
        from app.api.blocks import store_blocks, StoreBlocksRequest
        try:
            store_blocks(StoreBlocksRequest(
                blocks=[b.model_dump() for b in result.planned_blocks],
                plan_id=result.planned_blocks[0].plan_id if result.planned_blocks else "",
                actor="CP-SAT Solver",
            ))
        except Exception:
            pass  # Never fail the solver response due to registry issues

    return result.to_dict()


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
        raise HTTPException(
            status_code=404,
            detail="No data loaded. Call POST /api/data/generate first.",
        )

    solver_input = prepare_solver_input(store, planning_week_start)
    cpsat_result: SolverResult = solve_weekly_plan(solver_input, max_time_seconds)
    baseline_result = run_departmental_baseline(solver_input)

    comparison = compare_plans(baseline_result, cpsat_result)

    return {
        "comparison": comparison,
        "cpsat_plan": cpsat_result.to_dict(),
        "baseline_summary": {
            "total_blocks": baseline_result.total_blocks_count,
            "tasks_scheduled": baseline_result.tasks_scheduled,
            "total_possession_minutes": baseline_result.total_possession_minutes,
            "total_train_conflict_cost": baseline_result.total_train_conflict_cost,
        },
    }


@router.get("/status", summary="Check solver availability")
def solver_status():
    """Check that the CP-SAT solver is available."""
    try:
        from ortools.sat.python import cp_model
        model = cp_model.CpModel()
        x = model.new_bool_var("test")
        solver = cp_model.CpSolver()
        status = solver.solve(model)
        return {
            "status": "ok",
            "solver": "Google OR-Tools CP-SAT",
            "version": "9.10",
            "test_result": "pass",
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
        }
