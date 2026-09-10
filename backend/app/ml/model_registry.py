"""
Model Registry for RL Schedulers.

Tracks model metadata, training stages (Behavior Cloning, MaskablePPO Fine-Tuned),
evaluation metrics, and manages active production model checkpoints.
"""

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Default artifacts storage path
ARTIFACTS_DIR = Path(__file__).parent / "artifacts" / "rl_models"
REGISTRY_INDEX_FILE = ARTIFACTS_DIR / "registry.json"


@dataclass
class RLModelVersion:
    """Metadata container for an RL model artifact."""

    model_id: str
    version: str
    algorithm: str = "MaskablePPO"
    training_stage: str = "behavior_cloning"  # "behavior_cloning" | "rl_finetuned"
    training_episodes: int = 0
    training_scenarios: int = 0
    reward_config: Dict[str, Any] = field(default_factory=dict)
    feature_version: str = "v1"
    evaluation_metrics: Dict[str, Any] = field(default_factory=dict)
    cpsat_comparison: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    model_path: str = ""
    is_active: bool = False
    model_type: str = "sb3_maskable_ppo"  # "sb3_maskable_ppo" | "pytorch_policy"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RLModelVersion":
        return cls(**data)


class ModelRegistry:
    """Manages disk-backed versions and checkpoints of RL models."""

    def __init__(self, artifacts_dir: Optional[Path] = None):
        self.artifacts_dir = artifacts_dir or ARTIFACTS_DIR
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.artifacts_dir / "registry.json"
        self._ensure_index()

    def _ensure_index(self) -> None:
        if not self.index_file.exists():
            with open(self.index_file, "w", encoding="utf-8") as f:
                json.dump({"active_model_id": None, "models": []}, f, indent=2)

    def _load_index(self) -> Dict[str, Any]:
        self._ensure_index()
        try:
            with open(self.index_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"active_model_id": None, "models": []}

    def _save_index(self, data: Dict[str, Any]) -> None:
        with open(self.index_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def register_model(self, version: RLModelVersion) -> RLModelVersion:
        """Registers a newly trained model in the index."""
        index = self._load_index()
        models = index.get("models", [])

        # Remove existing if same ID
        models = [m for m in models if m.get("model_id") != version.model_id]

        if version.is_active or not index.get("active_model_id"):
            index["active_model_id"] = version.model_id
            version.is_active = True
            for m in models:
                m["is_active"] = False

        models.append(version.to_dict())
        index["models"] = models
        self._save_index(index)
        return version

    def get_model(self, model_id: str) -> Optional[RLModelVersion]:
        """Retrieves metadata for a specific model ID."""
        index = self._load_index()
        for m in index.get("models", []):
            if m.get("model_id") == model_id:
                return RLModelVersion.from_dict(m)
        return None

    def get_active_model(self) -> Optional[RLModelVersion]:
        """Retrieves currently designated active model version."""
        index = self._load_index()
        active_id = index.get("active_model_id")
        if not active_id:
            models = index.get("models", [])
            if models:
                return RLModelVersion.from_dict(models[-1])
            return None
        return self.get_model(active_id)

    def set_active_model(self, model_id: str) -> bool:
        """Designates a model as active for production inference."""
        index = self._load_index()
        found = False
        for m in index.get("models", []):
            if m.get("model_id") == model_id:
                m["is_active"] = True
                found = True
            else:
                m["is_active"] = False

        if found:
            index["active_model_id"] = model_id
            self._save_index(index)
        return found

    def list_models(self) -> List[RLModelVersion]:
        """Lists all registered models."""
        index = self._load_index()
        return [RLModelVersion.from_dict(m) for m in index.get("models", [])]

    def get_artifact_path(self, filename: str) -> Path:
        """Returns the full path to a model file within the artifacts directory."""
        return self.artifacts_dir / filename


# Global singleton instance
model_registry = ModelRegistry()
