"""
Feature Encoder — Transforms RailFlow state (tasks, candidate windows, resource state)
into numerical numpy tensors for RL policy networks.
"""

from datetime import date, datetime
from typing import Dict, List, Optional, Set

import numpy as np

from app.schemas.block import CandidateWindow
from app.schemas.enums import BlockType, Department, Severity
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.task import MaintenanceTask

# Constant dimensions
TASK_FEATURE_DIM = 21
WINDOW_FEATURE_DIM = 12
GLOBAL_FEATURE_DIM = 8

DEFAULT_MAX_TASKS = 50
DEFAULT_MAX_WINDOWS = 50


class FeatureEncoder:
    """Encodes scheduling scenario state into fixed-size numerical tensors."""

    def __init__(
        self,
        max_tasks: int = DEFAULT_MAX_TASKS,
        max_windows: int = DEFAULT_MAX_WINDOWS,
        corridor_ids: Optional[List[str]] = None,
        planning_week_start: Optional[date] = None,
    ):
        self.max_tasks = max_tasks
        self.max_windows = max_windows
        self.corridor_map: Dict[str, int] = {
            cid: idx for idx, cid in enumerate(corridor_ids or [])
        }
        self.total_corridors = max(1, len(self.corridor_map))
        self.planning_week_start = planning_week_start

    def get_corridor_code(self, corridor_id: str) -> float:
        """Returns normalized corridor index."""
        if corridor_id not in self.corridor_map:
            self.corridor_map[corridor_id] = len(self.corridor_map)
            self.total_corridors = max(1, len(self.corridor_map))
        return float(self.corridor_map[corridor_id]) / float(self.total_corridors)

    def encode_task(
        self,
        task: Optional[MaintenanceTask],
        is_scheduled: bool = False,
        is_deferred: bool = False,
    ) -> np.ndarray:
        """Encodes a single maintenance task into a fixed 20-dim feature vector."""
        feats = np.zeros(TASK_FEATURE_DIM, dtype=np.float32)
        if task is None:
            return feats

        # 0: priority score (0-100) -> 0..1
        p_score = getattr(task, "priority_score", None) or float(task.operational_impact or 50)
        feats[0] = float(p_score) / 100.0

        # 1: severity (LOW=0, MEDIUM=0.33, HIGH=0.66, CRITICAL=1.0) -> 0..1
        sev_map = {Severity.LOW: 0.0, Severity.MEDIUM: 0.33, Severity.HIGH: 0.66, Severity.CRITICAL: 1.0}
        feats[1] = sev_map.get(task.severity, 0.0)

        # 2: safety critical binary
        feats[2] = 1.0 if task.safety_critical else 0.0

        # 3: overdue days (normalized / 30)
        feats[3] = min(3.0, float(task.overdue_days) / 30.0)

        # 4: failure risk (0-100) -> 0..1
        f_risk = task.failure_risk if task.failure_risk is not None else 50.0
        feats[4] = float(f_risk) / 100.0

        # 5: work minutes (normalized / 240)
        feats[5] = float(task.estimated_work_minutes) / 240.0

        # 6: setup minutes (normalized / 60)
        feats[6] = float(task.setup_minutes) / 60.0

        # 7: clearance minutes (normalized / 60)
        feats[7] = float(task.clearance_minutes) / 60.0

        # 8, 9, 10: Department one-hot (TRACK, S_AND_T, TRD)
        dept_val = task.department.value if hasattr(task.department, "value") else str(task.department)
        feats[8] = 1.0 if dept_val == "ENGINEERING" else 0.0
        feats[9] = 1.0 if dept_val == "S_AND_T" else 0.0
        feats[10] = 1.0 if dept_val == "ELECTRICAL" else 0.0

        # 11, 12, 13, 14: Required block type (TRACK, SIGNAL, OHE, COMBINED)
        bt_val = task.required_block_type.value if hasattr(task.required_block_type, "value") else str(task.required_block_type)
        feats[11] = 1.0 if bt_val == "TRACK" else 0.0
        feats[12] = 1.0 if bt_val == "SIGNAL" else 0.0
        feats[13] = 1.0 if bt_val == "OHE" else 0.0
        feats[14] = 1.0 if bt_val == "COMBINED" else 0.0

        # 15: operational impact (0-100) -> 0..1
        feats[15] = float(task.operational_impact) / 100.0

        # 16: is scheduled status
        feats[16] = 1.0 if is_scheduled else 0.0

        # 17: is deferred status
        feats[17] = 1.0 if is_deferred else 0.0

        # 18: has dependencies
        feats[18] = 1.0 if (task.dependency_ids and len(task.dependency_ids) > 0) else 0.0

        # 19: normalized corridor code
        feats[19] = self.get_corridor_code(task.corridor_id)

        # 20: due-date offset relative to the planning start. Negative values
        # represent overdue work; positive values represent future deadlines.
        if task.due_at is not None and self.planning_week_start is not None:
            days_to_due = (task.due_at.date() - self.planning_week_start).days
            feats[20] = float(np.clip(days_to_due / 30.0, -1.0, 1.0))

        return feats

    def encode_window(
        self,
        window: Optional[CandidateWindow],
        tasks_in_window: Optional[List[MaintenanceTask]] = None,
    ) -> np.ndarray:
        """Encodes a candidate window into a fixed 12-dim feature vector."""
        feats = np.zeros(WINDOW_FEATURE_DIM, dtype=np.float32)
        if window is None:
            return feats

        tasks = tasks_in_window or []

        # 0: duration minutes (normalized / 300)
        feats[0] = float(window.duration_minutes) / 300.0

        # 1: passenger train conflict cost (normalized / 2000)
        feats[1] = min(5.0, float(window.train_conflict_cost) / 2000.0)

        # 2: goods conflict cost (normalized / 1000)
        feats[2] = min(5.0, float(window.goods_conflict_cost) / 1000.0)

        # 3: trains regulated count
        feats[3] = min(2.0, float(window.trains_regulated) / 5.0)

        # 4: start time hour of day (0..1)
        feats[4] = float(window.start_time.hour + window.start_time.minute / 60.0) / 24.0

        # 5: day of week (0..1)
        feats[5] = float(window.date.weekday()) / 7.0

        # 6: remaining capacity ratio
        total_time_used = sum(
            t.estimated_work_minutes + t.setup_minutes + t.clearance_minutes for t in tasks
        )
        remaining = max(0, window.duration_minutes - total_time_used)
        feats[6] = float(remaining) / max(1.0, float(window.duration_minutes))

        # 7: count of assigned tasks
        feats[7] = float(len(tasks)) / 5.0

        # 8: window is occupied (at least one task)
        feats[8] = 1.0 if len(tasks) > 0 else 0.0

        # 9: corridor code
        feats[9] = self.get_corridor_code(window.corridor_id)

        # 10: status valid
        valid_status = window.candidate_status.value if hasattr(window.candidate_status, "value") else str(window.candidate_status)
        feats[10] = 1.0 if valid_status == "VALID" else 0.0

        # 11: max train priority weight (normalized / 10.0)
        feats[11] = float(window.max_train_priority_weight) / 10.0

        return feats

    def encode_global(
        self,
        total_tasks: int,
        scheduled_count: int,
        deferred_count: int,
        total_windows: int,
        occupied_windows: int,
        crews: List[Crew],
        assigned_crew_count: int,
        cumulative_reward: float,
    ) -> np.ndarray:
        """Encodes global environment progress and state into an 8-dim vector."""
        feats = np.zeros(GLOBAL_FEATURE_DIM, dtype=np.float32)

        # 0: total tasks count (normalized / 100)
        feats[0] = float(total_tasks) / 100.0

        # 1: task completion progress ratio (scheduled + deferred) / total
        processed = scheduled_count + deferred_count
        feats[1] = float(processed) / max(1.0, float(total_tasks))

        # 2: schedule success ratio (scheduled / total)
        feats[2] = float(scheduled_count) / max(1.0, float(total_tasks))

        # 3: window occupancy ratio
        feats[3] = float(occupied_windows) / max(1.0, float(total_windows))

        # 4: total available crews (normalized / 20)
        feats[4] = float(len(crews)) / 20.0

        # 5: crew utilization ratio
        feats[5] = float(assigned_crew_count) / max(1.0, float(len(crews)))

        # 6: total windows count (normalized / 100)
        feats[6] = float(total_windows) / 100.0

        # 7: cumulative reward (scaled / 1000.0)
        feats[7] = np.tanh(float(cumulative_reward) / 1000.0)

        return feats

    def encode_full_state(
        self,
        tasks: List[MaintenanceTask],
        windows: List[CandidateWindow],
        scheduled_task_ids: Set[str],
        deferred_task_ids: Set[str],
        window_assignments: Dict[str, List[MaintenanceTask]],
        crews: List[Crew],
        cumulative_reward: float = 0.0,
    ) -> np.ndarray:
        """
        Builds a single flattened 1D observation vector:
        shape = (max_tasks * TASK_FEATURE_DIM + max_windows * WINDOW_FEATURE_DIM + GLOBAL_FEATURE_DIM,)
        """
        task_matrix = np.zeros((self.max_tasks, TASK_FEATURE_DIM), dtype=np.float32)
        for i in range(min(len(tasks), self.max_tasks)):
            t = tasks[i]
            is_sched = t.task_id in scheduled_task_ids
            is_def = t.task_id in deferred_task_ids
            task_matrix[i] = self.encode_task(t, is_sched, is_def)

        window_matrix = np.zeros((self.max_windows, WINDOW_FEATURE_DIM), dtype=np.float32)
        occupied_windows_count = 0
        for j in range(min(len(windows), self.max_windows)):
            w = windows[j]
            tasks_in_w = window_assignments.get(w.window_id, [])
            if tasks_in_w:
                occupied_windows_count += 1
            window_matrix[j] = self.encode_window(w, tasks_in_w)

        # Count active crews assigned
        assigned_crews = 0
        for tasks_in_w in window_assignments.values():
            for t in tasks_in_w:
                assigned_crews += t.required_crew_count

        global_vec = self.encode_global(
            total_tasks=len(tasks),
            scheduled_count=len(scheduled_task_ids),
            deferred_count=len(deferred_task_ids),
            total_windows=len(windows),
            occupied_windows=occupied_windows_count,
            crews=crews,
            assigned_crew_count=assigned_crews,
            cumulative_reward=cumulative_reward,
        )

        flat_obs = np.concatenate([task_matrix.flatten(), window_matrix.flatten(), global_vec])
        return flat_obs.astype(np.float32)

    @property
    def observation_dimension(self) -> int:
        """Returns the total number of features in the flattened observation."""
        return (
            self.max_tasks * TASK_FEATURE_DIM
            + self.max_windows * WINDOW_FEATURE_DIM
            + GLOBAL_FEATURE_DIM
        )
