"""
Integration test for Candidate Windows API endpoint (/api/windows).
"""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _admin_headers():
    login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_api_candidate_windows():
    # 1. Generate data store
    headers = _admin_headers()
    gen_res = client.post("/api/data/generate", headers=headers)
    assert gen_res.status_code == 200

    # 2. Query candidate windows for pilot corridor
    win_res = client.get("/api/windows/?corridor_id=CR-PNVL-ROHA&min_duration=30", headers=headers)
    assert win_res.status_code == 200
    data = win_res.json()

    assert data["corridor_id"] == "CR-PNVL-ROHA"
    assert "count" in data
    assert "windows" in data
    assert len(data["windows"]) > 0

    first_window = data["windows"][0]
    assert "window_id" in first_window
    assert first_window["duration_minutes"] >= 30
    assert first_window["candidate_status"] == "VALID"
