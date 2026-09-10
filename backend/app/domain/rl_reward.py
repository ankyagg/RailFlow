"""
RL Reward Function — Modular, configurable reward calculation for RailFlow.

Alters the RL policy towards high maintenance throughput, multi-department co-possession,
safety-critical prioritization, and minimal passenger/freight train disruption.
Designed to align directly with CP-SAT mathematical objective weights while supporting
step-by-step reinforcement learning rewards.
"""

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Set

from app.schemas.block import CandidateWindow
from app.schemas.task import MaintenanceTask


@dataclass
class RewardConfig:
    """Configurable weights for the RL reward function."""
    priority_weight: float = 10.0          # Scales task priority score (0-100)
    batching_bonus: float = 500.0          # Multi-department co-possession in same window
    urgency_weight: float = 15.0           # Additional reward per overdue day scheduled
    safety_critical_bonus: float = 200.0   # Extra bonus for scheduling safety-critical defect
    train_conflict_weight: float = 0.1     # Disruption penalty multiplier for passenger services
    goods_conflict_weight: float = 0.05    # Disruption penalty multiplier for freight services
    lateness_penalty_per_day: float = 10.0 # Penalty per day overdue for unscheduled tasks
    resource_idle_weight: float = 2.0      # Penalty per minute of track possession unused
    schedule_churn_penalty: float = 50.0   # Penalty per task moved from locked/baseline schedule
    invalid_action_penalty: float = -100.0 # Penalty when an agent attempts an invalid action
    deferral_penalty: float = -50.0        # Small penalty for explicitly deferring a task
    due_date_alignment_weight: float = 80.0  # Prefer windows close to defect deadlines


@dataclass
class RewardBreakdown:
    """Detailed accounting of reward components for explainability and logging."""
    maintenance_benefit: float = 0.0
    batching_bonus: float = 0.0
    urgency_bonus: float = 0.0
    safety_bonus: float = 0.0
    train_disruption_cost: float = 0.0
    goods_disruption_cost: float = 0.0
    lateness_penalty: float = 0.0
    resource_idle_penalty: float = 0.0
    schedule_churn_penalty: float = 0.0
    action_penalty: float = 0.0
    total_reward: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


def calculate_step_reward(
    task: Optional[MaintenanceTask],
    window: Optional[CandidateWindow],
    existing_tasks_in_window: List[MaintenanceTask],
    window_first_use: bool = False,
    config: Optional[RewardConfig] = None,
    is_churn: bool = False,
) -> RewardBreakdown:
    """
    Computes reward for assigning a single task to a candidate window during an episode step.

    Parameters:
    - task: The maintenance task being scheduled (None if deferral/no-op).
    - window: The candidate window selected (None if deferral/no-op).
    - existing_tasks_in_window: Tasks already committed to this window prior to this step.
    - window_first_use: True if this assignment opens the window (bears train disruption cost).
    - config: Custom weights (defaults to standard CP-SAT aligned weights).
    - is_churn: True if this assignment differs from a reference schedule.
    """
    cfg = config or RewardConfig()
    breakdown = RewardBreakdown()

    if task is None or window is None:
        # Deferral step
        breakdown.action_penalty = cfg.deferral_penalty
        breakdown.total_reward = cfg.deferral_penalty
        return breakdown

    # 1. Maintenance Benefit: priority_score * priority_weight
    priority_score = getattr(task, "priority_score", None)
    if priority_score is None:
        # Fall back to base priority if not pre-scored
        priority_score = float(getattr(task, "operational_impact", 50))
    breakdown.maintenance_benefit = float(priority_score) * cfg.priority_weight

    # 2. Urgency Bonus: overdue_days * urgency_weight
    if task.overdue_days > 0:
        breakdown.urgency_bonus = float(task.overdue_days) * cfg.urgency_weight

    # 3. Safety Critical Bonus
    if task.safety_critical:
        breakdown.safety_bonus = cfg.safety_critical_bonus

    # 3b. Due-date alignment. A due date is a deadline, not an exact
    # appointment, so this is a soft penalty rather than a hard constraint.
    if task.due_at is not None:
        days_from_due = abs((window.date - task.due_at.date()).days)
        breakdown.action_penalty -= cfg.due_date_alignment_weight * days_from_due

    # 4. Multi-Department Batching Bonus (Co-possession)
    # If adding this task introduces a new department into an already occupied window
    if existing_tasks_in_window:
        existing_depts = {t.department for t in existing_tasks_in_window}
        if task.department not in existing_depts:
            breakdown.batching_bonus = cfg.batching_bonus

    # 5. Train Disruption Cost (assessed only on window activation)
    if window_first_use:
        breakdown.train_disruption_cost = float(window.train_conflict_cost) * cfg.train_conflict_weight
        breakdown.goods_disruption_cost = float(window.goods_conflict_cost) * cfg.goods_conflict_weight

    # 6. Schedule Churn
    if is_churn:
        breakdown.schedule_churn_penalty = cfg.schedule_churn_penalty

    breakdown.total_reward = (
        breakdown.maintenance_benefit
        + breakdown.batching_bonus
        + breakdown.urgency_bonus
        + breakdown.safety_bonus
        - breakdown.train_disruption_cost
        - breakdown.goods_disruption_cost
        - breakdown.schedule_churn_penalty
        + breakdown.action_penalty
    )

    return breakdown


def calculate_terminal_penalties(
    unscheduled_tasks: List[MaintenanceTask],
    window_assignments: Dict[str, List[MaintenanceTask]],
    windows_dict: Dict[str, CandidateWindow],
    config: Optional[RewardConfig] = None,
) -> RewardBreakdown:
    """
    Computes end-of-episode penalties:
    - Unscheduled overdue tasks lateness penalty
    - Idle possession penalty for windows opened with low utilization
    """
    cfg = config or RewardConfig()
    breakdown = RewardBreakdown()

    # Lateness penalty for deferred/unscheduled tasks
    for task in unscheduled_tasks:
        if task.overdue_days > 0:
            breakdown.lateness_penalty += float(task.overdue_days) * cfg.lateness_penalty_per_day

    # Idle possession penalty for opened windows
    for window_id, tasks in window_assignments.items():
        if not tasks:
            continue
        window = windows_dict.get(window_id)
        if not window:
            continue
        total_work_minutes = sum(
            t.estimated_work_minutes + t.setup_minutes + t.clearance_minutes for t in tasks
        )
        idle_minutes = max(0, window.duration_minutes - total_work_minutes)
        if idle_minutes > 0:
            breakdown.resource_idle_penalty += idle_minutes * cfg.resource_idle_weight

    breakdown.total_reward = -breakdown.lateness_penalty - breakdown.resource_idle_penalty
    return breakdown


def calculate_total_schedule_reward(
    assigned_blocks: Dict[str, List[MaintenanceTask]],
    windows_dict: Dict[str, CandidateWindow],
    unscheduled_tasks: List[MaintenanceTask],
    config: Optional[RewardConfig] = None,
) -> RewardBreakdown:
    """
    Computes the complete objective reward for a full schedule, matching CP-SAT's formulation.
    """
    cfg = config or RewardConfig()
    breakdown = RewardBreakdown()

    scheduled_tasks: List[MaintenanceTask] = []
    for window_id, tasks in assigned_blocks.items():
        if not tasks:
            continue
        window = windows_dict.get(window_id)
        scheduled_tasks.extend(tasks)

        # Maintenance benefit, urgency, safety
        for t in tasks:
            p_score = getattr(t, "priority_score", None) or float(t.operational_impact or 50)
            breakdown.maintenance_benefit += float(p_score) * cfg.priority_weight
            if t.overdue_days > 0:
                breakdown.urgency_bonus += float(t.overdue_days) * cfg.urgency_weight
            if t.safety_critical:
                breakdown.safety_bonus += cfg.safety_critical_bonus

        # Co-possession batching bonus
        depts = {t.department for t in tasks}
        if len(depts) >= 2:
            breakdown.batching_bonus += cfg.batching_bonus

        # Train disruption costs
        if window:
            breakdown.train_disruption_cost += float(window.train_conflict_cost) * cfg.train_conflict_weight
            breakdown.goods_disruption_cost += float(window.goods_conflict_cost) * cfg.goods_conflict_weight

            total_used = sum(t.estimated_work_minutes + t.setup_minutes + t.clearance_minutes for t in tasks)
            idle_min = max(0, window.duration_minutes - total_used)
            breakdown.resource_idle_penalty += idle_min * cfg.resource_idle_weight

    # Lateness on unscheduled tasks
    for ut in unscheduled_tasks:
        if ut.overdue_days > 0:
            breakdown.lateness_penalty += float(ut.overdue_days) * cfg.lateness_penalty_per_day

    breakdown.total_reward = (
        breakdown.maintenance_benefit
        + breakdown.batching_bonus
        + breakdown.urgency_bonus
        + breakdown.safety_bonus
        - breakdown.train_disruption_cost
        - breakdown.goods_disruption_cost
        - breakdown.lateness_penalty
        - breakdown.resource_idle_penalty
    )

    return breakdown
