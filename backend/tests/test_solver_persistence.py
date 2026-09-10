from datetime import date, datetime

import pytest
from fastapi import HTTPException

import app.api.solve as solve_api
from app.auth.models import User, UserRole
from app.domain.solver import SolverResult
from app.schemas.block import PlannedBlock
from app.schemas.enums import BlockType


def test_solver_does_not_return_plan_when_block_persistence_fails(monkeypatch):
    result = SolverResult()
    result.status = "OPTIMAL"
    result.planned_blocks = [PlannedBlock(
        block_id="BLK-TEST-001", plan_id="PLAN-TEST", corridor_id="COR-TEST",
        date=date(2026, 9, 8), start_time=datetime(2026, 9, 8, 1, 0),
        end_time=datetime(2026, 9, 8, 2, 0), block_type=BlockType.TRACK,
    )]
    user = User(
        username="admin", role=UserRole.ADMIN, display_name="Administrator",
        designation="DRM", allowed_systems=[], color="rose",
    )
    monkeypatch.setattr(solve_api, "get_data_store", lambda: {"planned_blocks": {}})
    monkeypatch.setattr(solve_api, "prepare_solver_input", lambda *args, **kwargs: object())
    monkeypatch.setattr(solve_api, "solve_weekly_plan", lambda *args, **kwargs: result)
    # solve.py now imports _persist_blocks at module level, so patch it in solve_api's namespace.
    monkeypatch.setattr(solve_api, "_persist_blocks",
                        lambda *args, **kwargs: (_ for _ in ()).throw(
                            RuntimeError("database unavailable")))

    with pytest.raises(HTTPException) as exc:
        solve_api.run_solver(planning_week_start=date(2026, 9, 8), max_time_seconds=5,
                             planning_days=7, current_user=user)

    assert exc.value.status_code == 500
    assert "persistence failed" in exc.value.detail.lower()
