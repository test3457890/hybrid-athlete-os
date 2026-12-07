from conftest import enable
import importlib
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def phase1(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("ATHLETE_DB_PATH", str(path))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-only-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "secure test password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed
    importlib.reload(main)
    return TestClient(main.app), seed, path


def test_seed_idempotent_and_health(phase1):
    client, seed, path = phase1
    assert client.get("/api/health").json() == {"status": "ok"}
    seed.seed()
    seed.seed()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] == len(seed.EXERCISES)
        assert db.execute("SELECT COUNT(*) FROM meal_presets").fetchone()[0] == len(seed.STAPLES)
        assert json.loads(db.execute("SELECT blocked_allergens_json FROM users").fetchone()[0]) == ["example-allergen"]


def test_registration_and_roles(phase1):
    client, seed, path = phase1
    seed.seed()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong password 123"}).status_code == 401
    logged = client.post("/api/auth/login", json={
        "username": "admin", "password": "secure test password 123"
    })
    assert logged.status_code == 200
    headers = {"Authorization": f"Bearer {logged.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=headers).json()["role"] == "admin"
    invite = client.post("/api/auth/invites", headers=headers).json()["invite_code"]
    registration = {"username": "friend", "password": "secure member password 123",
                    "invite_code": invite, "blocked_allergens": ["Sesame"]}
    member = client.post("/api/auth/register", json=registration)
    assert member.status_code == 201
    member_headers = {"Authorization": f"Bearer {member.json()['access_token']}"}
    assert client.post("/api/auth/invites", headers=member_headers).status_code == 403
    assert client.get("/api/profile", headers=member_headers).json()["blocked_allergens"] == []
    enable(client, member_headers, "allergens")
    assert client.put("/api/profile/allergens", headers=member_headers, json={
        "blocked_allergens": ["Sesame"], "confirm": True
    }).status_code == 200
    assert client.get("/api/profile", headers=member_headers).json()["blocked_allergens"] == ["sesame"]
    assert client.put("/api/profile/allergens", headers=headers, json={
        "blocked_allergens": ["example"], "confirm": True
    }).status_code == 403
    assert client.post("/api/auth/register", json={**registration, "username": "other"}).status_code == 400
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT blocked_allergens_json FROM users WHERE username='friend'").fetchone()[0] == '["sesame"]'
