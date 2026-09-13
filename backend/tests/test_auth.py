"""
Tests for the RBAC authentication system.
"""

import pytest
import uuid
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


# ---------------------------------------------------------------------------
# Login tests
# ---------------------------------------------------------------------------
class TestLogin:
    def test_login_valid_engineering(self):
        res = client.post("/api/auth/login", json={
            "username": "eng_officer",
            "password": "railflow123",
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["user"]["role"] == "ENGINEERING"
        assert "tms" in data["user"]["allowed_systems"]
        assert "dashboard" in data["user"]["allowed_systems"]
        assert "smms" not in data["user"]["allowed_systems"]

    def test_login_valid_admin(self):
        res = client.post("/api/auth/login", json={
            "username": "admin",
            "password": "admin123",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["user"]["role"] == "ADMIN"
        assert "planner" in data["user"]["allowed_systems"]
        assert len(data["user"]["allowed_systems"]) == 7  # all systems including approvals

    def test_login_valid_snt(self):
        res = client.post("/api/auth/login", json={
            "username": "snt_inspector",
            "password": "railflow123",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["user"]["role"] == "S_AND_T"
        assert "smms" in data["user"]["allowed_systems"]
        assert "tms" not in data["user"]["allowed_systems"]

    def test_login_invalid_password(self):
        res = client.post("/api/auth/login", json={
            "username": "eng_officer",
            "password": "wrong_password",
        })
        assert res.status_code == 401
        assert "Invalid" in res.json()["detail"]

    def test_login_nonexistent_user(self):
        res = client.post("/api/auth/login", json={
            "username": "nobody",
            "password": "whatever",
        })
        assert res.status_code == 401


# ---------------------------------------------------------------------------
# Protected endpoint tests
# ---------------------------------------------------------------------------
class TestMe:
    def _get_token(self, username="eng_officer", password="railflow123"):
        res = client.post("/api/auth/login", json={
            "username": username,
            "password": password,
        })
        return res.json()["access_token"]

    def test_me_with_valid_token(self):
        token = self._get_token()
        res = client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {token}"
        })
        assert res.status_code == 200
        data = res.json()
        assert data["username"] == "eng_officer"
        assert data["role"] == "ENGINEERING"

    def test_me_without_token(self):
        res = client.get("/api/auth/me")
        assert res.status_code == 401


class TestUserCreation:
    def _get_token(self, username, password):
        res = client.post("/api/auth/login", json={
            "username": username,
            "password": password,
        })
        return res.json()["access_token"]

    def test_anyone_can_create_user_during_prototype_registration(self):
        username = f"test_{uuid.uuid4().hex[:12]}"
        res = client.post("/api/auth/users", json={
            "username": username,
            "password": "secure-test-password",
            "role": "ENGINEERING",
            "display_name": "Test Created User",
            "designation": "Test Engineer",
        })
        assert res.status_code == 201
        assert res.json()["username"] == username

    def test_registration_does_not_require_authentication(self):
        username = f"public_{uuid.uuid4().hex[:12]}"
        res = client.post("/api/auth/users", json={
            "username": username,
            "password": "secure-test-password",
            "role": "ENGINEERING",
            "display_name": "Blocked User",
        })
        assert res.status_code == 201

    def test_duplicate_username_is_rejected(self):
        token = self._get_token("admin", "admin123")
        res = client.post("/api/auth/users", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "username": "admin",
            "password": "secure-test-password",
            "role": "ADMIN",
            "display_name": "Duplicate Admin",
        })
        assert res.status_code == 409

    def test_me_with_invalid_token(self):
        res = client.get("/api/auth/me", headers={
            "Authorization": "Bearer invalid.token.here"
        })
        assert res.status_code == 401

    def test_engineering_cannot_access_coa_or_planner_api(self):
        token = self._get_token()
        headers = {"Authorization": f"Bearer {token}"}

        assert client.get("/api/trains/", headers=headers).status_code == 403
        assert client.get("/api/solve/status", headers=headers).status_code == 403

    def test_drm_can_access_all_system_api_scopes(self):
        token = self._get_token("admin", "admin123")
        headers = {"Authorization": f"Bearer {token}"}

        # The dependency is evaluated before the endpoint's data availability check.
        assert client.get("/api/trains/", headers=headers).status_code != 403
        assert client.get("/api/solve/status", headers=headers).status_code != 403


# ---------------------------------------------------------------------------
# Roles listing
# ---------------------------------------------------------------------------
class TestRoles:
    def test_list_roles(self):
        res = client.get("/api/auth/roles")
        assert res.status_code == 200
        roles = res.json()
        assert len(roles) == 5
        usernames = [r["username"] for r in roles]
        assert "eng_officer" in usernames
        assert "admin" in usernames

    def test_role_has_required_fields(self):
        res = client.get("/api/auth/roles")
        role = res.json()[0]
        assert "username" in role
        assert "role" in role
        assert "display_name" in role
        assert "allowed_systems" in role
        assert "color" in role
