from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.events import TrainEvent, TrainEventType, _plan_diff
from app.main import app


client = TestClient(app)
EVENT_PAYLOAD = {
    "event_type": "DELAY",
    "train_number": "12951",
    "corridor_id": "COR-BRC-ADI",
    "delay_minutes": 10,
    "date": "2026-09-08",
}


def _token(username: str, password: str) -> str:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    return response.json()["access_token"]


def test_event_ingestion_requires_jwt():
    response = client.post("/api/events/", json=EVENT_PAYLOAD)
    assert response.status_code == 401


def test_event_ingestion_requires_operations_role():
    token = _token("eng_officer", "railflow123")
    response = client.post(
        "/api/events/", json=EVENT_PAYLOAD,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_delay_requires_positive_minutes():
    with pytest.raises(ValidationError, match="delay_minutes"):
        TrainEvent(
            event_type=TrainEventType.DELAY,
            train_number="12951",
            corridor_id="COR-BRC-ADI",
            delay_minutes=0,
            date=date(2026, 9, 8),
        )


def test_cancel_rejects_delay_minutes():
    with pytest.raises(ValidationError, match="delay_minutes"):
        TrainEvent(
            event_type=TrainEventType.CANCEL,
            train_number="12951",
            corridor_id="COR-BRC-ADI",
            delay_minutes=5,
            date=date(2026, 9, 8),
        )


def test_plan_diff_reports_added_moved_and_removed_tasks():
    prior = [
        {
            "block_id": "BLK-OLD",
            "status": "PROPOSED",
            "locked": False,
            "corridor_id": "COR-A",
            "start_time": "2026-09-08T01:00:00",
            "end_time": "2026-09-08T02:00:00",
            "task_ids": ["T1", "T2"],
        },
        {
            "block_id": "BLK-LOCKED",
            "status": "APPROVED",
            "locked": True,
            "corridor_id": "COR-A",
            "start_time": "2026-09-08T03:00:00",
            "end_time": "2026-09-08T04:00:00",
            "task_ids": ["LOCKED-TASK"],
        },
    ]
    updated = [
        {
            "block_id": "BLK-NEW",
            "corridor_id": "COR-A",
            "start_time": "2026-09-08T02:00:00",
            "end_time": "2026-09-08T03:00:00",
            "task_ids": ["T1", "T3"],
        }
    ]

    assert _plan_diff(prior, updated) == {
        "added_task_ids": ["T3"],
        "moved_task_ids": ["T1"],
        "removed_task_ids": ["T2"],
    }
