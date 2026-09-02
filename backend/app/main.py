"""
RailFlow — AI-Powered Automatic Block Planning
FastAPI Application Entry Point

SIH 2026 Problem Statement 26027
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router

app = FastAPI(
    title="RailFlow — AI Block Planning",
    description=(
        "Decision-support and optimization platform for Indian Railways "
        "fixed-infrastructure maintenance block planning. Coordinates "
        "Engineering (P.Way), S&T, and Traction Distribution maintenance "
        "tasks into optimized block schedules using CP-SAT."
    ),
    version="0.1.0",
)

# CORS — allow React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "service": "railflow-backend",
        "version": "0.1.0",
    }


app.include_router(api_router, prefix="/api")
