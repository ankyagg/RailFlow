"""
RL Training Pipeline for RailFlow Block Scheduler.

Orchestrates:
Stage 1: Behavior Cloning (supervised pretraining from CP-SAT expert demonstrations)
Stage 2: MaskablePPO Fine-Tuning (reinforcement learning with action masking)
"""

import argparse
import logging
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
from sb3_contrib import MaskablePPO
from sb3_contrib.common.maskable.evaluation import evaluate_policy
from stable_baselines3.common.vec_env import DummyVecEnv

from app.domain.rl_environment import RailFlowSchedulingEnv
from app.domain.solver import SolverInput, solve_weekly_plan
from app.ml.behavior_cloning import (
    BehaviorCloningTrainer,
    DemonstrationDataset,
    extract_demonstrations,
)
from app.ml.model_registry import ARTIFACTS_DIR, RLModelVersion, model_registry
from app.ml.policy import RailFlowPolicyNet, get_maskable_ppo_policy_kwargs
from app.ml.scenario_generator import ScenarioGenerator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("railflow.rl.training")


def train_behavior_cloning(
    scenarios: List[SolverInput],
    epochs: int = 20,
    learning_rate: float = 1e-3,
    batch_size: int = 32,
    max_tasks: int = 50,
    max_windows: int = 50,
) -> Tuple[RailFlowPolicyNet, RLModelVersion]:
    """Runs Stage 1: Behavior Cloning from CP-SAT solutions."""
    logger.info(f"Starting Stage 1: Behavior Cloning on {len(scenarios)} scenarios...")

    all_obs = []
    all_acts = []
    all_masks = []

    for idx, scn in enumerate(scenarios):
        logger.info(f"Solving scenario {idx+1}/{len(scenarios)} with CP-SAT for demonstrations...")
        cpsat_res = solve_weekly_plan(scn, max_time_seconds=15)
        if cpsat_res.status in ("OPTIMAL", "FEASIBLE") and cpsat_res.planned_blocks:
            obs, acts, masks = extract_demonstrations(scn, cpsat_res)
            if len(acts) > 0:
                all_obs.append(obs)
                all_acts.append(acts)
                all_masks.append(masks)
                logger.info(f"Collected {len(acts)} state-action pairs from scenario {idx+1}")

    if not all_obs:
        logger.warning("No CP-SAT demonstrations could be extracted. Generating dummy dataset.")
        # Fallback minimal dataset to initialize network
        env = RailFlowSchedulingEnv(scenarios[0], max_tasks=max_tasks, max_windows=max_windows)
        obs, _ = env.reset()
        mask = env.action_masks()
        all_obs = [obs.reshape(1, -1)]
        all_acts = [np.array([int(np.where(mask)[0][0])])]
        all_masks = [mask.reshape(1, -1)]

    dataset_obs = np.vstack(all_obs)
    dataset_acts = np.concatenate(all_acts)
    dataset_masks = np.vstack(all_masks)

    dataset = DemonstrationDataset(dataset_obs, dataset_acts, dataset_masks)
    logger.info(f"Total demonstration samples: {len(dataset)}")

    obs_dim = dataset_obs.shape[1]
    action_dim = dataset_masks.shape[1]

    policy_net = RailFlowPolicyNet(obs_dim=obs_dim, action_dim=action_dim)
    trainer = BehaviorCloningTrainer(policy_net, learning_rate=learning_rate, batch_size=batch_size)

    history = trainer.train(dataset, epochs=epochs, validation_split=0.1)
    logger.info(f"BC Training complete. Final loss: {history['train_loss'][-1]:.4f}")

    # Save artifact
    model_id = f"bc_policy_{uuid.uuid4().hex[:8]}"
    model_filename = f"{model_id}.pt"
    save_path = model_registry.get_artifact_path(model_filename)

    torch.save(
        {
            "state_dict": policy_net.state_dict(),
            "obs_dim": obs_dim,
            "action_dim": action_dim,
            "max_tasks": max_tasks,
            "max_windows": max_windows,
        },
        save_path,
    )

    version_info = RLModelVersion(
        model_id=model_id,
        version="1.0.0-bc",
        algorithm="BehaviorCloning",
        training_stage="behavior_cloning",
        training_episodes=epochs,
        training_scenarios=len(scenarios),
        evaluation_metrics={
            "final_train_loss": float(history["train_loss"][-1]),
            "samples": len(dataset),
        },
        model_path=str(save_path),
        model_type="pytorch_policy",
        is_active=True,
    )

    model_registry.register_model(version_info)
    logger.info(f"Registered BC model {model_id} at {save_path}")
    return policy_net, version_info


def pretrain_ppo_from_experts(
    model: MaskablePPO,
    scenarios: List[SolverInput],
    max_tasks: int,
    max_windows: int,
    epochs: int = 5,
) -> int:
    """Warm-start PPO policy logits from CP-SAT expert actions."""
    observations: List[np.ndarray] = []
    actions: List[np.ndarray] = []
    masks: List[np.ndarray] = []

    for scenario in scenarios:
        expert_result = solve_weekly_plan(scenario, max_time_seconds=15)
        if expert_result.planned_blocks:
            obs, acts, action_masks = extract_demonstrations(scenario, expert_result)
            if len(acts) > 0:
                observations.append(obs)
                actions.append(acts)
                masks.append(action_masks)

    if not observations:
        return 0

    obs_tensor = torch.as_tensor(np.vstack(observations), dtype=torch.float32, device=model.device)
    action_tensor = torch.as_tensor(np.concatenate(actions), dtype=torch.long, device=model.device)
    action_masks = np.vstack(masks)
    optimizer = torch.optim.Adam(model.policy.parameters(), lr=1e-4)
    model.policy.set_training_mode(True)

    for _ in range(epochs):
        distribution = model.policy.get_distribution(obs_tensor, action_masks=action_masks)
        loss = -distribution.log_prob(action_tensor).mean()
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.policy.parameters(), max_norm=1.0)
        optimizer.step()

    return len(action_tensor)


def train_maskable_ppo(
    scenarios: List[SolverInput],
    total_timesteps: int = 2000,
    max_tasks: int = 50,
    max_windows: int = 50,
) -> Tuple[MaskablePPO, RLModelVersion]:
    """Runs Stage 2: MaskablePPO Fine-Tuning."""
    logger.info(f"Starting Stage 2: MaskablePPO on {len(scenarios)} scenarios (timesteps={total_timesteps})...")

    # Train across every scenario so the policy does not memorize one fixed
    # task/window arrangement.
    train_env = DummyVecEnv([
        lambda scenario=scenario: RailFlowSchedulingEnv(
            scenario,
            max_tasks=max_tasks,
            max_windows=max_windows,
        )
        for scenario in scenarios
    ])

    policy_kwargs = get_maskable_ppo_policy_kwargs(max_tasks=max_tasks, max_windows=max_windows)

    model = MaskablePPO(
        "MlpPolicy",
        train_env,
        policy_kwargs=policy_kwargs,
        learning_rate=3e-4,
        n_steps=128,
        batch_size=32,
        n_epochs=5,
        gamma=0.99,
        verbose=1,
    )

    expert_samples = pretrain_ppo_from_experts(
        model,
        scenarios,
        max_tasks=max_tasks,
        max_windows=max_windows,
    )
    logger.info("PPO expert warm-start complete: %s demonstration actions", expert_samples)

    logger.info("Fitting MaskablePPO agent...")
    model.learn(total_timesteps=total_timesteps)

    # Save artifact
    model_id = f"ppo_policy_{uuid.uuid4().hex[:8]}"
    model_filename = f"{model_id}.zip"
    save_path = model_registry.get_artifact_path(model_filename)
    model.save(str(save_path))

    version_info = RLModelVersion(
        model_id=model_id,
        version="1.0.0-ppo",
        algorithm="MaskablePPO",
        training_stage="rl_finetuned",
        training_episodes=total_timesteps // 50,
        training_scenarios=len(scenarios),
        model_path=str(save_path),
        model_type="sb3_maskable_ppo",
        is_active=True,
    )

    model_registry.register_model(version_info)
    logger.info(f"Registered PPO model {model_id} at {save_path}")
    return model, version_info


def run_training_pipeline(
    stage: str = "both",
    num_scenarios: int = 10,
    bc_epochs: int = 10,
    ppo_timesteps: int = 10000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Runs the full training workflow end-to-end."""
    logger.info(f"Initializing ScenarioGenerator with seed {seed}")
    gen = ScenarioGenerator(base_seed=seed)

    scenarios = []
    for i in range(num_scenarios):
        scn = gen.generate_scenario(seed=seed + i, task_sample_size=30)
        scenarios.append(scn)

    results = {}

    if stage in ("bc", "both"):
        _, bc_ver = train_behavior_cloning(scenarios, epochs=bc_epochs)
        results["behavior_cloning"] = bc_ver.to_dict()

    if stage in ("rl", "both"):
        _, ppo_ver = train_maskable_ppo(scenarios, total_timesteps=ppo_timesteps)
        results["rl_finetuned"] = ppo_ver.to_dict()

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RailFlow RL Training Pipeline")
    parser.add_argument("--stage", choices=["bc", "rl", "both"], default="both")
    parser.add_argument("--scenarios", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--timesteps", type=int, default=1500)
    parser.add_argument("--seed", type=int, default=42)

    args = parser.parse_args()
    res = run_training_pipeline(
        stage=args.stage,
        num_scenarios=args.scenarios,
        bc_epochs=args.epochs,
        ppo_timesteps=args.timesteps,
        seed=args.seed,
    )
    print("Training finished:", res)
