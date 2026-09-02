"""
API Router — registers all RailFlow REST endpoints.
"""

from fastapi import APIRouter

from app.api.data import router as data_router
from app.api.tasks import router as tasks_router
from app.api.trains import router as trains_router
from app.api.windows import router as windows_router

api_router = APIRouter()

api_router.include_router(tasks_router, prefix="/tasks", tags=["Maintenance Tasks"])
api_router.include_router(data_router, prefix="/data", tags=["Data Generation"])
api_router.include_router(trains_router, prefix="/trains", tags=["Trains & Timetable"])
api_router.include_router(windows_router, prefix="/windows", tags=["Candidate Windows"])
