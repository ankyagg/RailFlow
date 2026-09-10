"""
Scenario Generator for RL Training and Stress-Testing.

Generates diverse scheduling problem instances by perturbing task counts,
priorities, resource constraints, and corridor traffic patterns.
"""

import copy
import random
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.domain.solver import SolverInput, prepare_solver_input
from app.generators.seed_generator import PILOT_CORRIDORS, SeedGenerator
from app.schemas.enums import Severity
from app.schemas.task import MaintenanceTask


class ScenarioGenerator:
    """Produces varied SolverInput instances for RL training and evaluation."""

    def __init__(self, base_seed: int = 42, seed: Optional[int] = None):
        s = seed if seed is not None else base_seed
        self.base_seed = s
        self.random = random.Random(s)

    def generate_scenario(
        self,
        seed: Optional[int] = None,
        task_sample_size: Optional[int] = None,
        crew_reduction_ratio: float = 0.0,
        equipment_breakdown_ratio: float = 0.0,
        conflict_multiplier: float = 1.0,
        planning_week_start: Optional[date] = None,
        target_corridor_ids: Optional[List[str]] = None,
    ) -> SolverInput:
        """
        Generates a perturbed SolverInput instance.
        """
        rng = random.Random(seed if seed is not None else self.random.randint(1, 999999))
        week_start = planning_week_start or date(2026, 9, 8)

        # 1. Generate base synthetic data
        gen = SeedGenerator(seed=rng.randint(1, 100000), base_date=week_start)
        base_data = gen.generate_all()

        # Add movement & train data if present in global store or defaults
        from app.generators.timetable_generator import generate_timetable_and_movements
        trains, movements = generate_timetable_and_movements(base_date=week_start, days=7, use_coa=False)
        base_data["movements"] = movements
        base_data["trains"] = trains

        # 2. Perturb Tasks
        tasks: List[MaintenanceTask] = base_data["tasks"]
        if target_corridor_ids:
            tasks = [t for t in tasks if t.corridor_id in target_corridor_ids]

        if task_sample_size and task_sample_size < len(tasks):
            # Prioritize safety-critical, sample the rest
            critical = [t for t in tasks if t.safety_critical]
            non_crit = [t for t in tasks if not t.safety_critical]
            sample_needed = max(0, task_sample_size - len(critical))
            sampled_non_crit = rng.sample(non_crit, min(sample_needed, len(non_crit)))
            tasks = critical + sampled_non_crit

        # Randomize overdue days slightly for diversity
        for t in tasks:
            if rng.random() < 0.25:
                t.overdue_days = max(0, t.overdue_days + rng.randint(-2, 5))
            if rng.random() < 0.10:
                t.safety_critical = True
                t.severity = Severity.CRITICAL

        base_data["tasks"] = tasks

        # 3. Perturb Crews (Simulate labor shortages)
        if crew_reduction_ratio > 0.0:
            crews = base_data["crews"]
            keep_count = max(1, int(len(crews) * (1.0 - crew_reduction_ratio)))
            base_data["crews"] = rng.sample(crews, keep_count)
            kept_ids = {c.crew_id for c in base_data["crews"]}
            base_data["crew_availability"] = [
                ca for ca in base_data["crew_availability"] if ca.crew_id in kept_ids
            ]

        # 4. Perturb Equipment (Simulate machine downtime)
        if equipment_breakdown_ratio > 0.0:
            eqs = base_data["equipment"]
            keep_eq = max(1, int(len(eqs) * (1.0 - equipment_breakdown_ratio)))
            base_data["equipment"] = rng.sample(eqs, keep_eq)
            kept_eq_ids = {e.equipment_id for e in base_data["equipment"]}
            base_data["equipment_availability"] = [
                ea for ea in base_data["equipment_availability"] if ea.equipment_id in kept_eq_ids
            ]

        # 5. Build standard SolverInput
        solver_input = prepare_solver_input(
            store=base_data,
            planning_week_start=week_start,
            planning_days=7,
        )

        # 6. Apply conflict multiplier if not 1.0
        if conflict_multiplier != 1.0:
            for cor_wins in solver_input.windows.values():
                for d_wins in cor_wins.values():
                    for w in d_wins:
                        w.train_conflict_cost *= conflict_multiplier
                        w.goods_conflict_cost *= conflict_multiplier

        return solver_input
