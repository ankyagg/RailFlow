"""
RL Scheduling Service — Orchestrates RL inference, validation, persistence, and fallback.
"""

import logging
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from app.db.database import SessionLocal
from app.db.sync import save_planning_run_to_db
from app.domain.solver import SolverInput, SolverResult, prepare_solver_input, solve_weekly_plan
from app.ml.evaluation import compare_three_way
from app.ml.model_registry import RLModelVersion, model_registry
from app.ml.rl_scheduler import rl_schedule
from app.ml.training import run_training_pipeline
from app.schemas.block import PlannedBlock

logger = logging.getLogger("railflow.services.rl")
RL_MIN_CP_SAT_THROUGHPUT_RATIO = 0.90


def _get_locked_blocks(store: dict) -> List[PlannedBlock]:
    """Return all APPROVED/ACTIVE/locked blocks as PlannedBlock objects."""
    locked = []
    for block_dict in store.get("planned_blocks", {}).values():
        if block_dict.get("locked") or block_dict.get("status") in ("APPROVED", "ACTIVE"):
            try:
                locked.append(PlannedBlock(**block_dict))
            except Exception as e:
                logger.warning(f"[RLService] Could not parse locked block {block_dict.get('block_id')}: {e}")
    return locked


def solve_with_rl_service(
    store: dict,
    planning_week_start: Optional[date] = None,
    planning_days: int = 7,
    trigger: str = "MANUAL",
    triggered_by: str = "OPERATOR",
    model_version: Optional[RLModelVersion] = None,
    max_tasks: int = 50,
    max_windows: int = 50,
    fallback_to_cpsat: bool = True,
) -> Dict[str, Any]:
    """
    Executes RL block planning with safety verification and CP-SAT fallback.
    """
    run_id = f"RUN-RL-{uuid.uuid4().hex[:10].upper()}"
    plan_id = f"PLAN-{run_id}"
    started = datetime.now(timezone.utc)

    # 1. Register running state
    db = SessionLocal()
    try:
        save_planning_run_to_db(db, {
            "run_id": run_id,
            "plan_id": plan_id,
            "planning_horizon": "WEEKLY" if planning_days <= 7 else "MONTHLY",
            "trigger": trigger,
            "triggered_by": triggered_by,
            "planning_week_start": planning_week_start.isoformat() if planning_week_start else None,
            "planning_days": planning_days,
            "started_at": started.isoformat(),
            "status": "RUNNING",
            "scheduler_type": "RL",
        })
    finally:
        db.close()

    # 2. Extract state & prepare SolverInput
    locked_blocks = _get_locked_blocks(store)
    solver_input = prepare_solver_input(
        store=store,
        planning_week_start=planning_week_start,
        locked_blocks=locked_blocks,
        planning_days=planning_days,
    )
    resource_snapshot = {
        "crew_count": len(solver_input.crews),
        "crew_availability_count": len(solver_input.crew_availability),
        "equipment_count": len(solver_input.equipment),
        "equipment_availability_count": len(solver_input.equip_availability),
    }

    # 3. RL Inference
    used_scheduler = "RL"
    fallback_triggered = False
    try:
        result: SolverResult = rl_schedule(
            solver_input=solver_input,
            model_version=model_version,
            max_tasks=max_tasks,
            max_windows=max_windows,
        )
    except Exception as exc:
        if not fallback_to_cpsat:
            raise

        logger.exception("[RLService] RL inference failed; falling back to CP-SAT")
        result = solve_weekly_plan(solver_input, max_time_seconds=20)
        used_scheduler = "CPSAT_FALLBACK"
        fallback_triggered = True
        result.explanation["rl_quality_gate"] = "CP-SAT fallback: RL inference failed"
        result.explanation["rl_error"] = f"{type(exc).__name__}: {exc}"

    # 4. Quality gate: validity alone is insufficient. Compare throughput with
    # CP-SAT and reject materially weaker RL schedules.
    rl_tasks_scheduled = sum(len(block.task_ids) for block in result.planned_blocks)
    cpsat_reference = None
    if fallback_to_cpsat and rl_tasks_scheduled > 0:
        cpsat_reference = solve_weekly_plan(solver_input, max_time_seconds=20)

    throughput_too_low = (
        cpsat_reference is not None
        and rl_tasks_scheduled < int(
            sum(len(block.task_ids) for block in cpsat_reference.planned_blocks)
            * RL_MIN_CP_SAT_THROUGHPUT_RATIO
        )
    )

    # Fallback if RL produced invalid/empty output or materially underperforms
    # the same-instance CP-SAT reference plan.
    if fallback_to_cpsat and (
        not result.validation_passed
        or len(result.planned_blocks) == 0
        or throughput_too_low
    ):
        if len(solver_input.tasks) > 0:
            logger.warning(
                "[RLService] Falling back to CP-SAT: validation=%s, rl_tasks=%s, cpsat_tasks=%s",
                result.validation_passed,
                rl_tasks_scheduled,
                sum(len(block.task_ids) for block in cpsat_reference.planned_blocks)
                if cpsat_reference else None,
            )
            fallback_triggered = True
            used_scheduler = "CPSAT_FALLBACK"
            result = cpsat_reference or solve_weekly_plan(solver_input, max_time_seconds=20)
            result.explanation["rl_tasks_scheduled"] = rl_tasks_scheduled
            result.explanation["cpsat_tasks_scheduled"] = sum(
                len(block.task_ids) for block in result.planned_blocks
            )
            result.explanation["rl_quality_gate"] = "CP-SAT fallback: RL throughput below 90% or invalid"

    completed = datetime.now(timezone.utc)
    wall_secs = (completed - started).total_seconds()

    result_dict = result.to_dict()
    result_dict["locked_blocks_protected"] = len(locked_blocks)
    result_dict["run_id"] = run_id
    result_dict["plan_id"] = plan_id
    result_dict["scheduler_type"] = used_scheduler
    result_dict["fallback_triggered"] = fallback_triggered
    result_dict["blocks_produced"] = len(result.planned_blocks)
    result_dict["solver_wall_seconds"] = round(wall_secs, 2)
    result_dict.setdefault("explanation", {})["resource_snapshot"] = resource_snapshot

    # 5. Persist planned blocks
    if result.planned_blocks:
        from app.api.blocks import _persist_blocks
        try:
            _persist_blocks(
                blocks=[b.model_dump() for b in result.planned_blocks],
                plan_id=plan_id,
                actor=f"RL-Agent ({triggered_by})",
            )
        except Exception as e:
            logger.error(f"[RLService] Block persistence failed: {e}")

    # 6. Save completed planning run to DB
    snapshot = {k: v for k, v in result_dict.items() if k != "movements"}
    db = SessionLocal()
    try:
        save_planning_run_to_db(db, {
            "run_id": run_id,
            "plan_id": plan_id,
            "planning_horizon": "WEEKLY" if planning_days <= 7 else "MONTHLY",
            "trigger": trigger,
            "triggered_by": triggered_by,
            "planning_week_start": planning_week_start.isoformat() if planning_week_start else None,
            "planning_days": planning_days,
            "started_at": started.isoformat(),
            "completed_at": completed.isoformat(),
            "status": "OPTIMAL" if result.validation_passed else "FEASIBLE",
            "objective_value": result.objective_value,
            "tasks_considered": len(solver_input.tasks),
            "tasks_scheduled": sum(len(b.task_ids) for b in result.planned_blocks),
            "tasks_deferred": len(result.unscheduled_tasks),
            "blocks_produced": len(result.planned_blocks),
            "locked_blocks_protected": len(locked_blocks),
            "solver_wall_seconds": wall_secs,
            "scheduler_type": used_scheduler,
            "result_snapshot": snapshot,
        })
    finally:
        db.close()

    return result_dict


def compare_rl_cpsat_service(
    store: dict,
    planning_week_start: Optional[date] = None,
    planning_days: int = 7,
) -> Dict[str, Any]:
    """Runs 3-way benchmark comparison on current store."""
    locked_blocks = _get_locked_blocks(store)
    solver_input = prepare_solver_input(
        store=store,
        planning_week_start=planning_week_start,
        locked_blocks=locked_blocks,
        planning_days=planning_days,
    )
    return compare_three_way(solver_input, max_cpsat_seconds=15)
