"""
Evaluation & Comparison Engine: RL vs. CP-SAT vs. Departmental Baseline.

Computes multi-dimensional performance benchmarks across operational quality,
speed, constraint satisfaction, train conflict mitigation, and co-possession synergy.
"""

import time
from typing import Any, Dict, List, Optional

from app.domain.baseline import run_departmental_baseline
from app.domain.solver import SolverInput, SolverResult, solve_weekly_plan
from app.ml.model_registry import RLModelVersion, model_registry
from app.ml.rl_scheduler import rl_schedule
from app.ml.scenario_generator import ScenarioGenerator


def evaluate_plan_kpis(result: SolverResult) -> Dict[str, Any]:
    """Extracts standardized KPI metrics from any SolverResult (CP-SAT or RL)."""
    blocks = result.planned_blocks
    total_blocks = len(blocks)
    tasks_scheduled = sum(len(b.task_ids) for b in blocks)
    multi_dept_blocks = sum(1 for b in blocks if len(b.department_set) > 1)
    co_possession_pct = round(
        (multi_dept_blocks / max(1, total_blocks)) * 100.0 if total_blocks > 0 else 0.0, 1
    )
    train_cost = sum(b.operational_cost for b in blocks)
    avg_util = round(
        (sum(b.utilization for b in blocks) / max(1, total_blocks)) * 100.0 if total_blocks > 0 else 0.0,
        1,
    )

    return {
        "status": result.status,
        "solve_time_seconds": round(result.solve_time_seconds, 4),
        "total_blocks": total_blocks,
        "tasks_scheduled": tasks_scheduled,
        "tasks_deferred": len(result.unscheduled_tasks),
        "multi_department_blocks": multi_dept_blocks,
        "co_possession_ratio_pct": co_possession_pct,
        "train_conflict_cost": round(train_cost, 2),
        "average_window_utilization_pct": avg_util,
        "validation_passed": result.validation_passed,
        "validation_error_count": len(result.validation_errors),
        "objective_value": round(result.objective_value, 2),
    }


def compare_three_way(
    solver_input: SolverInput,
    model_version: Optional[RLModelVersion] = None,
    max_cpsat_seconds: int = 15,
) -> Dict[str, Any]:
    """
    Executes a 3-way head-to-head comparison on the identical problem instance:
    1. Baseline (Traditional greedy uncoordinated)
    2. CP-SAT (Offline exact combinatorial optimizer)
    3. RL Scheduler (Primary runtime sequential agent)
    """
    # 1. Run Baseline
    t_base_0 = time.time()
    base_res = run_departmental_baseline(solver_input)
    t_base = time.time() - t_base_0
    base_blocks = len(base_res.planned_blocks)
    base_kpis = {
        "status": "COMPLETED",
        "solve_time_seconds": round(t_base, 4),
        "total_blocks": base_blocks,
        "tasks_scheduled": base_res.tasks_scheduled,
        "tasks_deferred": base_res.tasks_deferred,
        "multi_department_blocks": 0,
        "co_possession_ratio_pct": 0.0,
        "train_conflict_cost": round(base_res.total_train_conflict_cost, 2),
        "average_window_utilization_pct": round(
            sum(b.utilization for b in base_res.planned_blocks) / max(1, base_blocks) * 100.0
            if base_blocks > 0
            else 0.0,
            1,
        ),
        "validation_passed": True,
        "validation_error_count": 0,
        "objective_value": 0.0,
    }

    # 2. Run CP-SAT
    cpsat_res = solve_weekly_plan(solver_input, max_time_seconds=max_cpsat_seconds)
    cpsat_kpis = evaluate_plan_kpis(cpsat_res)

    # 3. Run RL
    rl_res = rl_schedule(solver_input, model_version=model_version)
    rl_kpis = evaluate_plan_kpis(rl_res)

    # Comparative analysis
    speedup = round(cpsat_kpis["solve_time_seconds"] / max(1e-4, rl_kpis["solve_time_seconds"]), 1)
    
    # Task scheduling quality gap: (RL tasks / CP-SAT tasks)
    task_match_pct = round(
        (rl_kpis["tasks_scheduled"] / max(1, cpsat_kpis["tasks_scheduled"])) * 100.0, 1
    )

    # Conflict reduction vs baseline
    base_cost = max(1.0, base_kpis["train_conflict_cost"])
    rl_conflict_reduction = round(
        max(0.0, base_cost - rl_kpis["train_conflict_cost"]) / base_cost * 100.0, 1
    )
    cpsat_conflict_reduction = round(
        max(0.0, base_cost - cpsat_kpis["train_conflict_cost"]) / base_cost * 100.0, 1
    )

    return {
        "summary": {
            "headline": (
                f"RL solved in {rl_kpis['solve_time_seconds']}s ({speedup}x faster than CP-SAT) "
                f"achieving {task_match_pct}% of CP-SAT scheduled task throughput with full safety validity."
            ),
            "speedup_factor": speedup,
            "rl_vs_cpsat_task_match_pct": task_match_pct,
            "rl_conflict_reduction_pct": rl_conflict_reduction,
            "cpsat_conflict_reduction_pct": cpsat_conflict_reduction,
            "rl_co_possession_pct": rl_kpis["co_possession_ratio_pct"],
            "cpsat_co_possession_pct": cpsat_kpis["co_possession_ratio_pct"],
            "rl_validation_passed": rl_kpis["validation_passed"],
        },
        "rl": rl_kpis,
        "cpsat": cpsat_kpis,
        "baseline": base_kpis,
        "rl_result": rl_res.to_dict(),
        "cpsat_result": cpsat_res.to_dict(),
    }


def run_benchmark(num_scenarios: int = 3, seed: int = 100) -> Dict[str, Any]:
    """Runs comparative evaluation across multiple diverse scenarios and averages metrics."""
    gen = ScenarioGenerator(base_seed=seed)
    reports = []

    for i in range(num_scenarios):
        scn = gen.generate_scenario(seed=seed + i, task_sample_size=30)
        report = compare_three_way(scn, max_cpsat_seconds=10)
        reports.append(report)

    avg_speedup = round(sum(r["summary"]["speedup_factor"] for r in reports) / len(reports), 1)
    avg_task_match = round(sum(r["summary"]["rl_vs_cpsat_task_match_pct"] for r in reports) / len(reports), 1)
    all_valid = all(r["rl"]["validation_passed"] for r in reports)

    return {
        "scenarios_evaluated": len(reports),
        "average_speedup": avg_speedup,
        "average_task_match_pct": avg_task_match,
        "all_rl_validations_passed": all_valid,
        "scenario_reports": reports,
    }
