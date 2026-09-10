"""
PyTorch Policy & Value Networks for RailFlow RL Block Scheduler.

Provides:
1. RailFlowFeaturesExtractor: Structured feature extractor for MaskablePPO
2. RailFlowPolicyNet: Standalone Actor-Critic network for Behavior Cloning & direct PyTorch inference
3. Policy hyperparameter and configuration factories
"""

from typing import Dict, List, Optional, Tuple

import gymnasium as gym
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor

from app.ml.feature_encoder import (
    DEFAULT_MAX_TASKS,
    DEFAULT_MAX_WINDOWS,
    GLOBAL_FEATURE_DIM,
    TASK_FEATURE_DIM,
    WINDOW_FEATURE_DIM,
)


class RailFlowFeaturesExtractor(BaseFeaturesExtractor):
    """
    Custom Feature Extractor for MaskablePPO.
    Disentangles task features, candidate window features, and global schedule progress.
    """

    def __init__(
        self,
        observation_space: gym.Space,
        max_tasks: int = DEFAULT_MAX_TASKS,
        max_windows: int = DEFAULT_MAX_WINDOWS,
        features_dim: int = 256,
    ):
        super().__init__(observation_space, features_dim)
        self.max_tasks = max_tasks
        self.max_windows = max_windows

        self.task_total_dim = max_tasks * TASK_FEATURE_DIM
        self.window_total_dim = max_windows * WINDOW_FEATURE_DIM
        self.global_total_dim = GLOBAL_FEATURE_DIM

        # Task embedding network
        self.task_encoder = nn.Sequential(
            nn.Linear(TASK_FEATURE_DIM, 64),
            nn.ReLU(),
            nn.Linear(64, 32),
            nn.ReLU(),
        )

        # Window embedding network
        self.window_encoder = nn.Sequential(
            nn.Linear(WINDOW_FEATURE_DIM, 64),
            nn.ReLU(),
            nn.Linear(64, 32),
            nn.ReLU(),
        )

        # Global features encoder
        self.global_encoder = nn.Sequential(
            nn.Linear(GLOBAL_FEATURE_DIM, 32),
            nn.ReLU(),
        )

        # Aggregation layer: combined pooled embeddings -> output features_dim
        # Pooled task (32) + pooled window (32) + global (32) = 96
        self.fusion = nn.Sequential(
            nn.Linear(32 + 32 + 32, 128),
            nn.ReLU(),
            nn.Linear(128, features_dim),
            nn.ReLU(),
        )

    def forward(self, observations: torch.Tensor) -> torch.Tensor:
        batch_size = observations.shape[0]

        # Slice observations
        task_raw = observations[:, : self.task_total_dim].view(
            batch_size, self.max_tasks, TASK_FEATURE_DIM
        )
        win_start = self.task_total_dim
        win_end = win_start + self.window_total_dim
        window_raw = observations[:, win_start:win_end].view(
            batch_size, self.max_windows, WINDOW_FEATURE_DIM
        )
        global_raw = observations[:, win_end:]

        # Encode tasks and aggregate via mean pooling
        task_embeds = self.task_encoder(task_raw)  # (B, T, 32)
        task_pooled = torch.mean(task_embeds, dim=1)  # (B, 32)

        # Encode windows and aggregate via mean pooling
        win_embeds = self.window_encoder(window_raw)  # (B, W, 32)
        win_pooled = torch.mean(win_embeds, dim=1)  # (B, 32)

        # Encode global state
        global_embed = self.global_encoder(global_raw)  # (B, 32)

        # Fusion
        combined = torch.cat([task_pooled, win_pooled, global_embed], dim=1)
        return self.fusion(combined)


class RailFlowPolicyNet(nn.Module):
    """
    Standalone PyTorch Actor-Critic network used for:
    - Supervised Behavior Cloning (BC) from CP-SAT demonstrations
    - Lightweight inference without full SB3 dependencies
    - Policy evaluation and fine-tuning
    """

    def __init__(
        self,
        obs_dim: int,
        action_dim: int,
        hidden_dims: Tuple[int, ...] = (256, 128),
    ):
        super().__init__()
        self.obs_dim = obs_dim
        self.action_dim = action_dim

        # Shared trunk
        layers = []
        in_dim = obs_dim
        for h_dim in hidden_dims:
            layers.append(nn.Linear(in_dim, h_dim))
            layers.append(nn.LayerNorm(h_dim))
            layers.append(nn.ReLU())
            in_dim = h_dim
        self.trunk = nn.Sequential(*layers)

        # Policy head (logits)
        self.policy_head = nn.Linear(in_dim, action_dim)

        # Value head (scalar state-value estimate)
        self.value_head = nn.Linear(in_dim, 1)

    def forward(
        self,
        obs: torch.Tensor,
        action_mask: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Forward pass returning (logits, value).
        If action_mask is provided, masked-out actions receive -1e8 logits.
        """
        feats = self.trunk(obs)
        logits = self.policy_head(feats)
        value = self.value_head(feats)

        if action_mask is not None:
            # Mask out invalid actions
            logits = torch.where(action_mask, logits, torch.tensor(-1e8, device=logits.device))

        return logits, value

    def predict_action(
        self,
        obs_numpy: np.ndarray,
        action_mask_numpy: Optional[np.ndarray] = None,
        deterministic: bool = True,
    ) -> int:
        """Runs single-step inference from numpy observation."""
        self.eval()
        with torch.no_grad():
            obs_tensor = torch.from_numpy(obs_numpy).float().unsqueeze(0)
            mask_tensor = (
                torch.from_numpy(action_mask_numpy).bool().unsqueeze(0)
                if action_mask_numpy is not None
                else None
            )
            logits, _ = self.forward(obs_tensor, mask_tensor)

            if deterministic:
                action = torch.argmax(logits, dim=-1).item()
            else:
                probs = F.softmax(logits, dim=-1)
                dist = torch.distributions.Categorical(probs)
                action = dist.sample().item()
        return int(action)


def get_maskable_ppo_policy_kwargs(
    max_tasks: int = DEFAULT_MAX_TASKS,
    max_windows: int = DEFAULT_MAX_WINDOWS,
) -> dict:
    """Returns policy_kwargs for sb3_contrib.MaskablePPO."""
    return {
        "features_extractor_class": RailFlowFeaturesExtractor,
        "features_extractor_kwargs": {
            "max_tasks": max_tasks,
            "max_windows": max_windows,
            "features_dim": 128,
        },
        "net_arch": dict(pi=[128, 64], vf=[128, 64]),
        "activation_fn": nn.ReLU,
    }
