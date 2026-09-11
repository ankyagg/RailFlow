"""
RailFlow — AI-Powered Automatic Block Planning
FastAPI Application Entry Point

SIH 2026 Problem Statement 26027
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database tables and start the API."""
    settings.validate_security()
    from app.db.database import init_db
    init_db()
    yield


app = FastAPI(
    title="RailFlow — AI Block Planning",
    description=(
        "Decision-support and optimization platform for Indian Railways "
        "fixed-infrastructure maintenance block planning. Coordinates "
        "Engineering (P.Way), S&T, and Traction Distribution maintenance "
        "tasks into optimized block schedules using CP-SAT. "
        "Integrates XGBoost failure-risk prediction (ML Phase 14)."
    ),
    version="0.2.0",
    lifespan=lifespan,
)

# CORS — allow React dev server and local origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
def health_check():
    """Health check endpoint."""
    from app.ml.failure_risk_model import _DEPS_AVAILABLE, _MODEL_PATH
    import os
    return {
        "status": "ok",
        "service": "railflow-backend",
        "version": "0.2.0",
        "ml_ready": _DEPS_AVAILABLE and os.path.exists(_MODEL_PATH),
    }


app.include_router(api_router, prefix="/api")
