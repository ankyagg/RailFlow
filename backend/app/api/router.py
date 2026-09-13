"""
API Router — registers all RailFlow REST endpoints.
"""

from fastapi import APIRouter, Depends

from app.api.data import router as data_router
from app.api.tasks import router as tasks_router
from app.api.trains import router as trains_router
from app.api.windows import router as windows_router
from app.api.solve import router as solve_router
from app.api.ml import router as ml_router
from app.api.corridors import router as corridors_router
from app.api.approvals import router as approvals_router
from app.api.blocks import router as blocks_router
from app.api.audit import router as audit_router
from app.api.events import router as events_router
from app.api.track_distribution import router as track_distribution_router
from app.api.recovery import router as recovery_router
from app.auth.router import router as auth_router
from app.auth.jwt_handler import get_current_user

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
protected = {"dependencies": [Depends(get_current_user)]}

api_router.include_router(tasks_router, prefix="/tasks", tags=["Maintenance Tasks"], **protected)
api_router.include_router(data_router, prefix="/data", tags=["Data Generation"], **protected)
api_router.include_router(trains_router, prefix="/trains", tags=["Trains & Timetable"], **protected)
api_router.include_router(windows_router, prefix="/windows", tags=["Candidate Windows"], **protected)
api_router.include_router(solve_router, prefix="/solve", tags=["Solver & RL Optimization"], **protected)
api_router.include_router(ml_router, prefix="/ml", tags=["ML — Failure Risk"], **protected)
api_router.include_router(corridors_router, prefix="/corridors", tags=["Corridors & Geodata"], **protected)
api_router.include_router(approvals_router, prefix="/block-approvals", tags=["Block Approval Workflow"], **protected)
api_router.include_router(blocks_router, prefix="/blocks", tags=["Planned Blocks Registry"], **protected)
api_router.include_router(audit_router, prefix="/audit", tags=["Audit Trail"], **protected)
api_router.include_router(events_router, prefix="/events", tags=["Live Events"], **protected)
api_router.include_router(track_distribution_router, prefix="/traffic", tags=["Track Distribution & Divergence"], **protected)
api_router.include_router(recovery_router, prefix="/recovery", tags=["Traffic Recovery"], **protected)

