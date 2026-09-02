"""
Integration test for Candidate Windows API endpoint (/api/windows).
"""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_api_candidate_windows():
    # 1. Generate data store
    gen_res = client.post("/api/data/generate")
    assert gen_res.status_code == 200

    # 2. Query candidate windows for pilot corridor
    win_res = client.get("/api/windows/?corridor_id=COR-KYN-KSRA&min_duration=60")
    assert win_res.status_code == 200
    data = win_res.json()

    assert data["corridor_id"] == "COR-KYN-KSRA"
    assert "count" in data
    assert "windows" in data
    assert len(data["windows"]) > 0

    first_window = data["windows"][0]
    assert "window_id" in first_window
    assert first_window["duration_minutes"] >= 60
    assert first_window["candidate_status"] == "VALID"
