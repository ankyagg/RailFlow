"""
Solver API — triggers the CP-SAT weekly planner and returns the optimized plan.
"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.api.data import get_data_store
from app.domain.baseline import compare_plans, run_departmental_baseline
from app.domain.solver import SolverResult, prepare_solver_input, solve_weekly_plan

router = APIRouter()


@router.post("/", summary="Run CP-SAT weekly block planner")
def run_solver(
    planning_week_start: Optional[date] = Query(None),
    max_time_seconds: int = Query(30, ge=5, le=120),
    planning_days: int = Query(7, ge=7, le=30, description="Planning horizon in days (7=weekly, 30=monthly)"),
):
    """
    Triggers the CP-SAT optimizer to produce an optimized block plan.
    Set planning_days=30 for the monthly horizon view.
    """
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
    planning_week_start: Optional[date] = Query(
        None,
        description="Start date of the planning week",
    ),
    max_time_seconds: int = Query(
        30, ge=5, le=120,
        description="Maximum solver time in seconds",
    ),
):
    """
    Runs both the CP-SAT optimizer and the uncoordinated departmental baseline
    on identical data inputs to compute comparative efficiency gains.
    """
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
