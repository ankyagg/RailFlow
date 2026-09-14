"""Regression coverage for formal block approval and corridor resolution."""

import pytest
from fastapi import HTTPException

from app.services import block_approval
from app.api import blocks
from app.auth.models import User, UserRole


def test_assessment_resolves_registered_pilot_corridor_missing_from_map(monkeypatch):
    """A valid optimizer corridor must not fail because map CSV coverage is partial."""
    registered_corridor = {
        "corridor_id": "WR-BCT-MEL",
        "name": "Mumbai Central – Marine Lines",
        "km_start": 0,
        "km_end": 5,
        "number_of_tracks": 4,
    }
    monkeypatch.setattr(block_approval, "_load_corridors", lambda: [])
    monkeypatch.setattr(
        block_approval,
        "get_data_store",
        lambda: {"corridors": [registered_corridor]},
    )

    assert block_approval._corridor("WR-BCT-MEL") == registered_corridor


def test_assessment_rejects_corridor_not_in_any_registered_source(monkeypatch):
    monkeypatch.setattr(block_approval, "_load_corridors", lambda: [])
    monkeypatch.setattr(block_approval, "get_data_store", lambda: {"corridors": []})

    assert block_approval._corridor("UNKNOWN-CORRIDOR") is None


def _user(role: UserRole) -> User:
    return User(
        username="test-user",
        role=role,
        display_name="Test Officer",
        designation="Test",
    )


def test_combined_block_cannot_receive_final_line_clear_with_pending_departments(monkeypatch):
    store = {
        "planned_blocks": {
            "BLK-COMBINED-001": {
                "block_id": "BLK-COMBINED-001",
                "block_type": "COMBINED",
                "department_set": ["ENGINEERING", "S_AND_T", "TRACTION"],
                "dept_concurrences": {"ENGINEERING": {"officer": "JE"}},
                "status": "DEPT_CONCURRED",
                "locked": False,
            }
        }
    }
    monkeypatch.setattr(blocks, "get_data_store", lambda: store)

    with pytest.raises(HTTPException) as error:
        blocks.approve_block(
            "BLK-COMBINED-001",
            blocks.ApproveRequest(inspector="DRM", conditions=""),
            _user(UserRole.ADMIN),
        )

    assert error.value.status_code == 409
    assert "S_AND_T" in str(error.value.detail)
    assert "TRACTION" in str(error.value.detail)


def test_department_concurrence_requires_matching_department_role(monkeypatch):
    store = {
        "planned_blocks": {
            "BLK-COMBINED-002": {
                "block_id": "BLK-COMBINED-002",
                "block_type": "COMBINED",
                "department_set": ["ENGINEERING", "S_AND_T", "TRACTION"],
                "status": "PROPOSED",
                "dept_concurrences": {},
            }
        }
    }
    monkeypatch.setattr(blocks, "get_data_store", lambda: store)

    with pytest.raises(HTTPException) as error:
        blocks.dept_concur(
            "BLK-COMBINED-002",
            blocks.DeptConcurrenceRequest(
                department="TRACTION",
                officer_name="Engineering Officer",
            ),
            _user(UserRole.ENGINEERING),
        )

    assert error.value.status_code == 403
