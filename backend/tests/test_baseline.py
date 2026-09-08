"""
Tests for Phase 8 — Baseline Comparison Engine.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _admin_headers():
    login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


class TestBaselineComparison:
    """Tests comparing the uncoordinated departmental baseline with CP-SAT."""

    @pytest.fixture(autouse=True)
    def _generate_data(self):
        """Ensure fresh synthetic data is loaded."""
        res = client.post("/api/data/generate", headers=_admin_headers())
        assert res.status_code == 200

    def test_compare_endpoint_returns_metrics(self):
        res = client.post("/api/solve/compare?max_time_seconds=15", headers=_admin_headers())
        assert res.status_code == 200
        data = res.json()
        assert "comparison" in data
        assert "cpsat_plan" in data
        assert "baseline_summary" in data

        comp = data["comparison"]
        assert "summary" in comp
        assert "cpsat" in comp
        assert "baseline" in comp

        # Check key comparative metrics exist
        assert "block_reduction_pct" in comp["summary"]
        assert "train_disruption_reduction_pct" in comp["summary"]
        assert "co_possession_ratio_pct" in comp["summary"]
        assert comp["baseline"]["co_possession_ratio_pct"] == 0.0

    def test_baseline_has_no_shared_blocks(self):
        res = client.post("/api/solve/compare?max_time_seconds=15", headers=_admin_headers())
        data = res.json()
        base = data["comparison"]["baseline"]
        assert base["multi_department_blocks"] == 0
