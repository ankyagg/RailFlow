"""
RL Scheduler — High-level interface for reinforcement-learning-driven block scheduling.

Mirrors the API of app.domain.solver.solve_weekly_plan, returning standard SolverResult
objects populated with PlannedBlocks, post-solve mathematical validations, and
operational explainability data.
"""

import time
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import torch
from sb3_contrib import MaskablePPO

from app.domain.rl_environment import RailFlowSchedulingEnv
from app.domain.solver import SolverInput, SolverResult
from app.ml.model_registry import RLModelVersion, model_registry
from app.ml.policy import RailFlowPolicyNet

# In-memory model cache for fast inference
_MODEL_CACHE: Dict[str, Any] = {}


def _model_limits(model: Any) -> Optional[tuple[int, int]]:
    """Recover task/window limits from a trained model's spaces."""
    observation_shape = getattr(getattr(model, "observation_space", None), "shape", None)
    action_count = getattr(getattr(model, "action_space", None), "n", None)
    if not observation_shape or len(observation_shape) != 1 or not action_count:
        return None

    observation_dimension = int(observation_shape[0])
    for task_limit in range(1, 201):
        for window_limit in range(1, 201):
            expected_observation = task_limit * 21 + window_limit * 12 + 8
            expected_actions = task_limit * (window_limit + 1)
            if expected_observation == observation_dimension and expected_actions == int(action_count):
                return task_limit, window_limit
    return None


def load_cached_model(version_info: RLModelVersion) -> Any:
    """Loads and caches an RL model from disk."""
    model_id = version_info.model_id
    if model_id in _MODEL_CACHE:
        return _MODEL_CACHE[model_id]

    model_path = Path(version_info.model_path)
    if not model_path.exists():
        raise FileNotFoundError(f"Model artifact not found at: {model_path}")

    if version_info.model_type == "pytorch_policy":
        # Load state dict
        checkpoint = torch.load(model_path, map_location="cpu")
        obs_dim = checkpoint.get("obs_dim", 1608)
        action_dim = checkpoint.get("action_dim", 2550)
        net = RailFlowPolicyNet(obs_dim=obs_dim, action_dim=action_dim)
        net.load_state_dict(checkpoint["state_dict"])
        net.eval()
        _MODEL_CACHE[model_id] = net
        return net
    else:
        # Load MaskablePPO
        ppo_model = MaskablePPO.load(str(model_path))
        _MODEL_CACHE[model_id] = ppo_model
        return ppo_model


def rl_schedule(
    solver_input: SolverInput,
    model_version: Optional[RLModelVersion] = None,
    max_tasks: int = 50,
    max_windows: int = 50,
) -> SolverResult:
    """
    Executes RL-driven maintenance possession scheduling.

    Runs sequential greedy/probabilistic action selection using the trained
    MaskablePPO or Behavior-Cloned policy with real-time hard-constraint masking.
    """
    t0 = time.time()
    # Resolve the model before creating the environment so its trained space
    # dimensions remain the source of truth for inference.
    active_version = model_version or model_registry.get_active_model()
    model = None
    if active_version and active_version.model_path and Path(active_version.model_path).exists():
        try:
            model = load_cached_model(active_version)
        except Exception:
            model = None

    model_limits = _model_limits(model) if model is not None else None
    environment_max_tasks, environment_max_windows = model_limits or (max_tasks, max_windows)
    env = RailFlowSchedulingEnv(
        solver_input=solver_input,
        max_tasks=environment_max_tasks,
        max_windows=environment_max_windows,
    )

    if not env.tasks:
        result = SolverResult()
        result.status = "NO_TASKS"
        result.explanation = {"message": "No open tasks to schedule"}
        return result

    obs, info = env.reset()
    done = False
    step_count = 0
    max_steps = env.max_steps

    while not done and step_count < max_steps:
        step_count += 1
        mask = env.action_masks()

        if not np.any(mask):
            break

        if model is not None:
            if isinstance(model, MaskablePPO):
                action, _ = model.predict(obs, action_masks=mask, deterministic=True)
                action = int(action)
            elif isinstance(model, RailFlowPolicyNet):
                action = model.predict_action(obs, mask, deterministic=True)
            else:
                # Fallback: select first valid non-defer action if available, else defer
                valid_indices = np.where(mask)[0]
                action = int(valid_indices[0])
        else:
            # Fallback heuristic: select highest priority valid assignment
            valid_indices = np.where(mask)[0]
            # Prefer non-deferral actions
            non_defer = [a for a in valid_indices if (a % (env.max_windows + 1)) != env.max_windows]
            action = int(non_defer[0] if non_defer else valid_indices[0])

        obs, reward, terminated, truncated, step_info = env.step(action)
        done = terminated or truncated

    solve_time = time.time() - t0
    result = env.get_solver_result(solve_time_seconds=solve_time)

    # Attach model metadata to explanation
    if active_version:
        result.explanation["model_id"] = active_version.model_id
        result.explanation["model_version"] = active_version.version
        result.explanation["training_stage"] = active_version.training_stage
        result.explanation["algorithm"] = active_version.algorithm

    return result
