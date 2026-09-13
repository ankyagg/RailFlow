"""
Gymnasium Scheduling Environment for RailFlow — Phase 1.

Formulates weekly railway maintenance possession scheduling as a sequential
Markov Decision Process (MDP) with action masking. Compatible with Gymnasium
and Stable-Baselines3 (MaskablePPO).
"""

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from app.domain.compatibility import check_crew_availability
from app.domain.rl_constraints import compute_action_mask
from app.domain.rl_reward import (
    RewardBreakdown,
    RewardConfig,
    calculate_step_reward,
    calculate_terminal_penalties,
    calculate_total_schedule_reward,
)
from app.domain.solver import SolverInput, SolverResult, validate_solution
from app.ml.feature_encoder import (
    DEFAULT_MAX_TASKS,
    DEFAULT_MAX_WINDOWS,
    FeatureEncoder,
)
from app.schemas.block import CandidateWindow, PlannedBlock
from app.schemas.enums import (
    BlockType,
    CandidateStatus,
    PlannedBlockStatus,
    PlanningHorizon,
    PlanningRunStatus,
)
from app.schemas.planning import PlanningRun
from app.schemas.task import MaintenanceTask


class RailFlowSchedulingEnv(gym.Env):
    """
    Gymnasium environment for railway maintenance possession scheduling.

    State:
      Observation vector encoding all candidate tasks, candidate windows,
      corridors, and current scheduling allocations.

    Action Space:
      Discrete(max_tasks * (max_windows + 1))
      - For task t and window w: `action = t * (max_windows + 1) + w`
        assigns task t to window w.
      - If `w == max_windows`: defers task t to next planning horizon.

    Reward:
      Modular combination of maintenance value, co-possession synergy,
      safety bonuses, train disruption penalties, and idle track possession cost.
    """

    metadata = {"render_modes": ["human"]}

    def __init__(
        self,
        solver_input: SolverInput,
        reward_config: Optional[RewardConfig] = None,
        max_tasks: int = DEFAULT_MAX_TASKS,
        max_windows: int = DEFAULT_MAX_WINDOWS,
        max_steps_factor: float = 2.0,
    ):
        super().__init__()
        self.solver_input = solver_input
        self.reward_config = reward_config or RewardConfig()
        self.max_tasks = max_tasks
        self.max_windows = max_windows

        # Extract tasks: score and sort by priority descending
        raw_tasks = [t for t in solver_input.tasks if getattr(t, "status", "OPEN") == "OPEN"]
        self.tasks: List[MaintenanceTask] = sorted(
            raw_tasks,
            key=lambda t: (getattr(t, "priority_score", 0.0) or 0.0, t.overdue_days),
            reverse=True,
        )[: self.max_tasks]

        # Extract all valid candidate windows across all corridors & dates
        raw_windows: List[CandidateWindow] = []
        for cor_dict in solver_input.windows.values():
            for win_list in cor_dict.values():
                for w in win_list:
                    if w.candidate_status == CandidateStatus.VALID:
                        raw_windows.append(w)

        # Sort windows by start_time
        self.windows: List[CandidateWindow] = sorted(
            raw_windows, key=lambda w: w.start_time
        )[: self.max_windows]

        # Lookup tables for quick retrieval
        self.tasks_map: Dict[str, MaintenanceTask] = {t.task_id: t for t in self.tasks}
        self.windows_map: Dict[str, CandidateWindow] = {w.window_id: w for w in self.windows}

        # Corridor list
        corridor_ids = list(solver_input.windows.keys())
        self.feature_encoder = FeatureEncoder(
            max_tasks=self.max_tasks,
            max_windows=self.max_windows,
            corridor_ids=corridor_ids,
            planning_week_start=solver_input.planning_week_start,
        )

        # Action and Observation spaces
        self.total_actions = self.max_tasks * (self.max_windows + 1)
        self.action_space = spaces.Discrete(self.total_actions)
        self.observation_space = spaces.Box(
            low=-100.0,
            high=100.0,
            shape=(self.feature_encoder.observation_dimension,),
            dtype=np.float32,
        )

        self.max_steps = int(len(self.tasks) * max_steps_factor) + 5
        self.current_step = 0

        # Episode state variables
        self.scheduled_task_ids: Set[str] = set()
        self.deferred_task_ids: Set[str] = set()
        self.window_assignments: Dict[str, List[MaintenanceTask]] = {}
        self.window_first_use: Set[str] = set()
        self.cumulative_reward: float = 0.0
        self.history_actions: List[Tuple[int, int]] = []
        self._action_mask_cache_key: Optional[Tuple[Any, ...]] = None
        self._action_mask_cache: Optional[np.ndarray] = None

    def reset(
        self,
        *,
        seed: Optional[int] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        super().reset(seed=seed)
        self.current_step = 0
        self.scheduled_task_ids = set()
        self.deferred_task_ids = set()
        self.window_assignments = {w.window_id: [] for w in self.windows}
        self.window_first_use = set()
        self.cumulative_reward = 0.0
        self.history_actions = []
        self._action_mask_cache_key = None
        self._action_mask_cache = None

        obs = self._get_observation()
        info = {
            "tasks_count": len(self.tasks),
            "windows_count": len(self.windows),
            "scheduled_count": 0,
            "deferred_count": 0,
        }
        return obs, info

    def action_masks(self) -> np.ndarray:
        """Returns 1D boolean array indicating valid actions for MaskablePPO."""
        assignment_state = tuple(
            (window_id, tuple(task.task_id for task in tasks))
            for window_id, tasks in sorted(self.window_assignments.items())
            if tasks
        )
        cache_key = (
            tuple(sorted(self.scheduled_task_ids)),
            tuple(sorted(self.deferred_task_ids)),
            assignment_state,
        )
        if cache_key == self._action_mask_cache_key and self._action_mask_cache is not None:
            return self._action_mask_cache.copy()

        mask = compute_action_mask(
            tasks=self.tasks,
            windows=self.windows,
            scheduled_task_ids=self.scheduled_task_ids,
            deferred_task_ids=self.deferred_task_ids,
            window_assignments=self.window_assignments,
            crews=self.solver_input.crews,
            crew_availability=self.solver_input.crew_availability,
            equipment=self.solver_input.equipment,
            equip_availability=self.solver_input.equip_availability,
            locked_blocks=self.solver_input.locked_blocks,
            max_tasks=self.max_tasks,
            max_windows=self.max_windows,
        )
        self._action_mask_cache_key = cache_key
        self._action_mask_cache = mask
        return mask.copy()

    def get_action_mask(self) -> np.ndarray:
        """Alias for action_masks() for external callers."""
        return self.action_masks()

    def decode_action(self, action: int) -> Tuple[int, int]:
        """Decodes flat action into (task_idx, window_idx)."""
        t_idx = action // (self.max_windows + 1)
        w_idx = action % (self.max_windows + 1)
        return t_idx, w_idx

    def encode_action(self, t_idx: int, w_idx: int) -> int:
        """Encodes (task_idx, window_idx) into flat action."""
        return t_idx * (self.max_windows + 1) + w_idx

    def step(self, action: int) -> Tuple[np.ndarray, float, bool, bool, Dict[str, Any]]:
        self.current_step += 1
        mask = self.action_masks()

        # Check mask compliance
        if not mask[action]:
            # Invalid action attempted
            obs = self._get_observation()
            penalty = self.reward_config.invalid_action_penalty
            self.cumulative_reward += penalty
            info = {"error": "Invalid action selected by policy", "action": action}
            # Terminate if stuck or repeated violation
            terminated = self.current_step >= self.max_steps
            return obs, penalty, terminated, False, info

        t_idx, w_idx = self.decode_action(action)
        self.history_actions.append((t_idx, w_idx))

        step_breakdown = RewardBreakdown()

        if t_idx < len(self.tasks):
            task = self.tasks[t_idx]

            # Case 1: Defer action
            if w_idx == self.max_windows:
                self.deferred_task_ids.add(task.task_id)
                step_breakdown = calculate_step_reward(
                    task=None,
                    window=None,
                    existing_tasks_in_window=[],
                    config=self.reward_config,
                )
            # Case 2: Schedule action
            elif w_idx < len(self.windows):
                window = self.windows[w_idx]
                existing_in_w = self.window_assignments[window.window_id]
                first_use = window.window_id not in self.window_first_use

                step_breakdown = calculate_step_reward(
                    task=task,
                    window=window,
                    existing_tasks_in_window=existing_in_w,
                    window_first_use=first_use,
                    config=self.reward_config,
                )

                # Commit state
                self.scheduled_task_ids.add(task.task_id)
                existing_in_w.append(task)
                if first_use:
                    self.window_first_use.add(window.window_id)

            self._action_mask_cache_key = None
            self._action_mask_cache = None

        step_reward = step_breakdown.total_reward
        self.cumulative_reward += step_reward

        # Check termination
        processed_tasks = len(self.scheduled_task_ids) + len(self.deferred_task_ids)
        all_tasks_processed = processed_tasks >= len(self.tasks)
        max_steps_reached = self.current_step >= self.max_steps

        # Check if any feasible action remains (besides all-defer)
        updated_mask = self.action_masks()
        no_actions_left = not np.any(updated_mask)

        terminated = all_tasks_processed or no_actions_left
        truncated = max_steps_reached and not terminated

        # At terminal state, apply terminal penalties (lateness on unscheduled + idle track)
        if terminated or truncated:
            unscheduled = [
                t for t in self.tasks if t.task_id not in self.scheduled_task_ids
            ]
            term_breakdown = calculate_terminal_penalties(
                unscheduled_tasks=unscheduled,
                window_assignments=self.window_assignments,
                windows_dict=self.windows_map,
                config=self.reward_config,
            )
            step_reward += term_breakdown.total_reward
            self.cumulative_reward += term_breakdown.total_reward

        obs = self._get_observation()
        info = {
            "step_reward": step_reward,
            "cumulative_reward": self.cumulative_reward,
            "scheduled_count": len(self.scheduled_task_ids),
            "deferred_count": len(self.deferred_task_ids),
            "terminated": terminated,
            "truncated": truncated,
        }

        return obs, step_reward, terminated, truncated, info

    def _get_observation(self) -> np.ndarray:
        return self.feature_encoder.encode_full_state(
            tasks=self.tasks,
            windows=self.windows,
            scheduled_task_ids=self.scheduled_task_ids,
            deferred_task_ids=self.deferred_task_ids,
            window_assignments=self.window_assignments,
            crews=self.solver_input.crews,
            cumulative_reward=self.cumulative_reward,
        )

    def get_solver_result(self, solve_time_seconds: float = 0.0) -> SolverResult:
        """
        Converts the completed RL episode state into a standard RailFlow SolverResult
        including PlannedBlocks, validations, and structured explanations.
        """
        result = SolverResult()
        result.solve_time_seconds = solve_time_seconds

        plan_id = f"PLAN-RL-{uuid.uuid4().hex[:8].upper()}"
        block_counter = 1

        for window_id, assigned_tasks in self.window_assignments.items():
            if not assigned_tasks:
                continue
            window = self.windows_map.get(window_id)
            if not window:
                continue

            dept_set = sorted(list(set(t.department.value for t in assigned_tasks)))
            t_ids = [t.task_id for t in assigned_tasks]

            b_types = set(t.required_block_type for t in assigned_tasks)
            if len(dept_set) > 1 or len(b_types) > 1 or BlockType.COMBINED in b_types:
                bt = BlockType.COMBINED
            else:
                bt = list(b_types)[0]

            total_work = sum(
                t.estimated_work_minutes + t.setup_minutes + t.clearance_minutes
                for t in assigned_tasks
            )
            utilization = min(1.0, total_work / max(1, window.duration_minutes))

            iso_reqs = []
            if any(t.power_isolation_required for t in assigned_tasks):
                iso_reqs.append("POWER_ISOLATION")
            if any(t.signal_disconnection_required for t in assigned_tasks):
                iso_reqs.append("SIGNAL_DISCONNECTION")
            if any(t.track_occupation_required for t in assigned_tasks):
                iso_reqs.append("TRACK_OCCUPATION")

            assigned_eq = list(set(eq for t in assigned_tasks for eq in t.required_equipment_ids))

            assigned_crews = []
            for task in assigned_tasks:
                crew_ok, _, crew_id = check_crew_availability(
                    task,
                    window.start_time,
                    window.end_time,
                    self.solver_input.crews,
                    self.solver_input.crew_availability,
                )
                if crew_ok and crew_id:
                    assigned_crews.append(crew_id)
            assigned_crews = sorted(set(assigned_crews))

            explanation = {
                "window_selected": window.window_id,
                "corridor": window.corridor_id,
                "date": window.date.isoformat(),
                "time_window": f"{window.start_time.strftime('%H:%M')} – {window.end_time.strftime('%H:%M')}",
                "tasks_batched": len(t_ids),
                "departments": dept_set,
                "co_possession": len(dept_set) > 1,
                "total_work_minutes": total_work,
                "window_duration_minutes": window.duration_minutes,
                "utilization_pct": round(utilization * 100, 1),
                "train_conflict_cost": window.train_conflict_cost,
                "goods_conflict_cost": window.goods_conflict_cost,
                "scheduler": "RL_AGENT",
                "selection_rationale": f"RL agent scheduled {len(t_ids)} tasks across {len(dept_set)} departments with {round(utilization*100, 1)}% utilization.",
            }

            block = PlannedBlock(
                block_id=f"BLK-{plan_id[-8:]}-{block_counter:03d}",
                plan_id=plan_id,
                corridor_id=window.corridor_id,
                date=window.date,
                start_time=window.start_time,
                end_time=window.end_time,
                block_type=bt,
                task_ids=t_ids,
                department_set=dept_set,
                crew_ids=assigned_crews,
                equipment_ids=assigned_eq,
                isolation_requirements=iso_reqs,
                status=PlannedBlockStatus.PROPOSED,
                objective_score=round(sum(t.priority_score or 0 for t in assigned_tasks), 2),
                operational_cost=round(window.train_conflict_cost + window.goods_conflict_cost, 2),
                utilization=round(utilization, 3),
                explanation=explanation,
            )
            result.planned_blocks.append(block)
            block_counter += 1

        # Unscheduled / Deferred tasks
        result.unscheduled_tasks = [
            t.task_id for t in self.tasks if t.task_id not in self.scheduled_task_ids
        ]
        for tid in result.unscheduled_tasks:
            result.deferral_reasons[tid] = "Deferred by RL scheduling policy to avoid train conflicts or due to resource/window capacity"

        # Validate with post-solve validation
        val_ok, val_errs = validate_solution(
            result.planned_blocks, self.tasks_map, self.windows_map
        )
        result.validation_passed = val_ok
        result.validation_errors = val_errs
        result.status = "OPTIMAL" if (val_ok and len(result.planned_blocks) > 0) else "FEASIBLE"
        result.objective_value = round(self.cumulative_reward, 2)

        data_hash = hashlib.md5(
            f"{len(self.tasks)}-{len(self.windows)}-{self.solver_input.planning_week_start}".encode()
        ).hexdigest()[:12]

        result.planning_run = PlanningRun(
            run_id=f"RUN-RL-{uuid.uuid4().hex[:8].upper()}",
            plan_id=plan_id,
            planning_horizon=PlanningHorizon.WEEKLY,
            data_version=f"synth-{data_hash}",
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            status=PlanningRunStatus.OPTIMAL if val_ok else PlanningRunStatus.FEASIBLE,
            objective_value=result.objective_value,
            tasks_considered=len(self.tasks),
            tasks_scheduled=len(self.scheduled_task_ids),
            tasks_deferred=len(result.unscheduled_tasks),
        )

        multi_dept_count = sum(1 for b in result.planned_blocks if len(b.department_set) > 1)
        result.explanation = {
            "scheduler": "RL_MaskablePPO",
            "solver_status": result.status,
            "solve_time_seconds": round(solve_time_seconds, 2),
            "total_windows_evaluated": len(self.windows),
            "blocks_created": len(result.planned_blocks),
            "multi_department_co_possessions": multi_dept_count,
            "co_possession_rate_pct": (
                round((multi_dept_count / max(1, len(result.planned_blocks))) * 100, 1)
                if result.planned_blocks
                else 0.0
            ),
            "corridors_covered": len(set(b.corridor_id for b in result.planned_blocks)),
            "validation_passed": val_ok,
            "cumulative_reward": round(self.cumulative_reward, 2),
        }

        return result
