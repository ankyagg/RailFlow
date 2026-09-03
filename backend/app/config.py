"""
RailFlow Application Settings.
Reads from .env file — never hard-codes secrets.
"""
import os
from pathlib import Path

# Load .env at import time (simple implementation, no python-dotenv needed)
_env_path = Path(__file__).resolve().parents[1] / ".env"
if _env_path.exists():
    with open(_env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, val = line.partition("=")
                os.environ.setdefault(key.strip(), val.strip())


class Settings:
    # RailRadar
    RAILRADAR_API_KEY: str = os.environ.get("RAILRADAR_API_KEY", "")
    RAILRADAR_BASE_URL: str = os.environ.get("RAILRADAR_BASE_URL", "https://api.railradar.in/v1")

    # JWT
    JWT_SECRET_KEY: str = os.environ.get("JWT_SECRET_KEY", "railflow-dev-secret")
    JWT_ALGORITHM: str = os.environ.get("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_HOURS: int = int(os.environ.get("JWT_EXPIRE_HOURS", "8"))

    # ML
    ML_AUTO_TRAIN: bool = os.environ.get("ML_AUTO_TRAIN", "false").lower() == "true"

    @property
    def railradar_headers(self) -> dict:
        return {"Authorization": f"Bearer {self.RAILRADAR_API_KEY}"}

    @property
    def railradar_available(self) -> bool:
        return bool(self.RAILRADAR_API_KEY)


settings = Settings()
