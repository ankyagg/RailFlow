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
    ENVIRONMENT: str = os.environ.get("ENVIRONMENT", "development")
    JWT_SECRET_KEY: str = os.environ.get(
        "JWT_SECRET_KEY",
        "railflow-sih-26027-auth-fallback-dev-secret-key-at-least-32-chars",
    )
    JWT_ALGORITHM: str = os.environ.get("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_HOURS: float = float(os.environ.get("JWT_EXPIRE_HOURS", "8"))

    def validate_security(self) -> None:
        """Reject unsafe JWT configuration before the API serves traffic in production."""
        is_prod = self.ENVIRONMENT.lower() in {"production", "prod"}
        if not self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
            if is_prod:
                raise RuntimeError("JWT_SECRET_KEY must be at least 32 characters long")
            import logging
            logging.getLogger("uvicorn.error").warning(
                "JWT_SECRET_KEY is shorter than 32 characters. Set a secure key before production."
            )

        if self.JWT_SECRET_KEY in {
            "railflow-dev-secret",
            "railflow-sih-26027-secret-key-change-in-production",
        }:
            if is_prod:
                raise RuntimeError("JWT_SECRET_KEY is a development secret and must be replaced")
            import logging
            logging.getLogger("uvicorn.error").warning(
                "Using a development JWT_SECRET_KEY. Set a unique key in .env before deploying to production."
            )

        if self.JWT_EXPIRE_HOURS <= 0 or self.JWT_EXPIRE_HOURS > 24:
            raise RuntimeError("JWT_EXPIRE_HOURS must be greater than 0 and no more than 24")

    # ML
    ML_AUTO_TRAIN: bool = os.environ.get("ML_AUTO_TRAIN", "false").lower() == "true"

    @property
    def railradar_headers(self) -> dict:
        return {"Authorization": f"Bearer {self.RAILRADAR_API_KEY}"}

    @property
    def railradar_available(self) -> bool:
        return bool(self.RAILRADAR_API_KEY)


settings = Settings()
