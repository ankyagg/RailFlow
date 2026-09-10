"""
Behavior Cloning (Imitation Learning) for RailFlow RL Scheduler.

Extracts expert demonstration trajectories from CP-SAT optimal solutions
and trains the initial policy network via supervised learning.
"""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset, TensorDataset

from app.domain.rl_environment import RailFlowSchedulingEnv
from app.domain.solver import SolverInput, SolverResult, solve_weekly_plan
from app.ml.policy import RailFlowPolicyNet


class DemonstrationDataset(Dataset):
    """PyTorch Dataset holding (observation, action, action_mask) tuples."""

    def __init__(self, observations: np.ndarray, actions: np.ndarray, masks: np.ndarray):
        self.obs = torch.from_numpy(observations).float()
        self.actions = torch.from_numpy(actions).long()
        self.masks = torch.from_numpy(masks).bool()

    def __len__(self) -> int:
        return len(self.actions)

    def __getitem__(self, idx: int):
        return self.obs[idx], self.actions[idx], self.masks[idx]


def extract_demonstrations(
    solver_input: SolverInput,
    solver_result: SolverResult,
    env: Optional[RailFlowSchedulingEnv] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulates the sequence of CP-SAT assignments inside RailFlowSchedulingEnv
    to capture expert (obs, action, mask) pairs.
    """
    environment = env or RailFlowSchedulingEnv(solver_input)
    environment.reset()

    observations = []
    actions = []
    masks = []

    # Map task_id -> task index in env
    task_idx_map = {t.task_id: i for i, t in enumerate(environment.tasks)}
    window_idx_map = {w.window_id: j for j, w in enumerate(environment.windows)}

    # Sequence of scheduled actions from CP-SAT planned blocks
    for block in solver_result.planned_blocks:
        w_id = block.explanation.get("window_selected")
        if w_id not in window_idx_map:
            continue
        w_idx = window_idx_map[w_id]

        for t_id in block.task_ids:
            if t_id not in task_idx_map:
                continue
            t_idx = task_idx_map[t_id]
            action = environment.encode_action(t_idx, w_idx)

            mask = environment.action_masks()
            if mask[action]:
                obs = environment._get_observation()
                observations.append(obs)
                actions.append(action)
                masks.append(mask)
                environment.step(action)

    # Add defer actions for unscheduled tasks
    for u_id in solver_result.unscheduled_tasks:
        if u_id in task_idx_map:
            t_idx = task_idx_map[u_id]
            defer_action = environment.encode_action(t_idx, environment.max_windows)
            mask = environment.action_masks()
            if mask[defer_action]:
                obs = environment._get_observation()
                observations.append(obs)
                actions.append(defer_action)
                masks.append(mask)
                environment.step(defer_action)

    if not actions:
        return np.empty((0, environment.observation_space.shape[0]), dtype=np.float32), np.empty((0,), dtype=np.int64), np.empty((0, environment.total_actions), dtype=bool)

    return (
        np.array(observations, dtype=np.float32),
        np.array(actions, dtype=np.int64),
        np.array(masks, dtype=bool),
    )


class BehaviorCloningTrainer:
    """Trains RailFlowPolicyNet using supervised imitation learning from CP-SAT demonstrations."""

    def __init__(
        self,
        policy_net: RailFlowPolicyNet,
        learning_rate: float = 1e-3,
        batch_size: int = 32,
        device: str = "cpu",
    ):
        self.policy = policy_net.to(device)
        self.device = device
        self.optimizer = torch.optim.AdamW(self.policy.parameters(), lr=learning_rate, weight_decay=1e-4)
        self.batch_size = batch_size

    def train(
        self,
        dataset: DemonstrationDataset,
        epochs: int = 15,
        validation_split: float = 0.2,
    ) -> Dict[str, Any]:
        """Runs supervised training loop."""
        n_val = int(len(dataset) * validation_split)
        n_train = len(dataset) - n_val

        if n_val > 0:
            train_set, val_set = torch.utils.data.random_split(dataset, [n_train, n_val])
            val_loader = DataLoader(val_set, batch_size=self.batch_size, shuffle=False)
        else:
            train_set = dataset
            val_loader = None

        train_loader = DataLoader(train_set, batch_size=self.batch_size, shuffle=True)

        history = {"train_loss": [], "val_accuracy": [], "epochs": epochs}

        for epoch in range(epochs):
            self.policy.train()
            total_loss = 0.0
            total_samples = 0

            for obs_batch, act_batch, mask_batch in train_loader:
                obs_batch = obs_batch.to(self.device)
                act_batch = act_batch.to(self.device)
                mask_batch = mask_batch.to(self.device)

                self.optimizer.zero_grad()
                logits, _ = self.policy(obs_batch, mask_batch)

                loss = F.cross_entropy(logits, act_batch)
                loss.backward()
                nn.utils.clip_grad_norm_(self.policy.parameters(), max_norm=1.0)
                self.optimizer.step()

                total_loss += loss.item() * len(act_batch)
                total_samples += len(act_batch)

            avg_loss = total_loss / max(1, total_samples)
            history["train_loss"].append(avg_loss)

            # Evaluate validation accuracy
            val_acc = 0.0
            if val_loader:
                self.policy.eval()
                correct = 0
                val_total = 0
                with torch.no_grad():
                    for v_obs, v_act, v_mask in val_loader:
                        v_obs = v_obs.to(self.device)
                        v_act = v_act.to(self.device)
                        v_mask = v_mask.to(self.device)
                        v_logits, _ = self.policy(v_obs, v_mask)
                        preds = torch.argmax(v_logits, dim=-1)
                        correct += (preds == v_act).sum().item()
                        val_total += len(v_act)
                val_acc = correct / max(1, val_total)
            history["val_accuracy"].append(val_acc)

        return history
