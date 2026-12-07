import importlib
import io
import json
import os
import zipfile
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from conftest import enable
from fastapi.testclient import TestClient


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "testing-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "test admin password 123")
    monkeypatch.delenv("ATHLETE_ADMIN_ALLERGENS", raising=False)
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "privacy.db"))
    monkeypatch.setenv("ATHLETE_CHROMA_PATH", str(tmp_path / "chroma"))
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    client = TestClient(main.app)

    def authenticate(username, password, invite=None):
        route = "register" if invite else "login"
        data = {"username": username, "password": password}
        if invite:
            data["invite_code"] = invite
        result = client.post(f"/api/auth/{route}", json=data).json()
        return result["user"]["id"], {"Authorization": "Bearer " + result["access_token"]}

    owner = authenticate("admin", "test admin password 123")

    def member(username="friend"):
        invite = client.post("/api/auth/invites", headers=owner[1]).json()["invite_code"]
        return authenticate(username, "test member password 123", invite)

    return client, owner, member


def test_default_denies_optional_processing_and_server_rejects_stale_choice(accounts, monkeypatch):
    client, (_, headers), _ = accounts
    from app import coach, media, wearables
    from app.database import connect

    def unexpected(*args):
        pytest.fail("Optional processing ran before choice")

    monkeypatch.setattr(coach, "ollama", unexpected)
    monkeypatch.setattr(media, "ollama", unexpected)
    monkeypatch.setattr(wearables, "garmin_preview", unexpected)
    readiness = {"date": "2026-12-07", "energy_1_to_10": 6}
    defaults = client.get("/api/privacy", headers=headers)
    assert defaults.headers["cache-control"] == "no-store"
    assert all(not choice["enabled"] for choice in defaults.json().values())
    for route, payload in {
        "/api/readiness": readiness,
        "/api/nutrition/food": {"date": "2026-12-07", "meal_name": "Sample", "ingredients": "rice", "calories": 150},
        "/api/nutrition/photo-scan": {"image_base64": "test"},
        "/api/voice/speak": {"text": "Sample"},
        "/api/wearables/garmin/preview": {"api_key": "test-placeholder", "date": "2026-12-07"},
        "/api/coach/chat": {"message": "Sample"},
        "/api/visuals": {"kind": "exercise", "prompt": "Sample"},
        "/api/squads": {"name": "Test squad"},
    }.items():
        assert client.post(route, headers=headers, json=payload).status_code == 403, route
    workout = client.post("/api/workouts", headers=headers, json={"date": "2026-12-07", "split_type": "upper"}).json()
    assert client.post(f"/api/workouts/{workout['id']}/complete", headers=headers).status_code == 200
    with connect() as db:
        assert db.execute("SELECT count(*) FROM memory_entries").fetchone()[0] == 0
    enable(client, headers, "readiness")
    second_device = client.post("/api/auth/login", json={
        "username": "admin", "password": "test admin password 123",
    }).json()
    other = {"Authorization": "Bearer " + second_device["access_token"]}
    assert client.post("/api/readiness", headers=other, json=readiness).status_code == 201
    assert client.put("/api/privacy/readiness", headers=headers, json={
        "enabled": False, "revision": 1,
    }).status_code == 200
    assert client.post("/api/readiness", headers=other, json=readiness).status_code == 403
    assert client.put("/api/privacy/readiness", headers=other, json={
        "enabled": True, "revision": 1,
    }).status_code == 409


def test_memory_can_be_disabled_independently_of_chat(accounts, monkeypatch, tmp_path):
    client, (owner_id, headers), _ = accounts
    from app import coach
    from app.database import connect

    monkeypatch.setattr(coach, "ollama", lambda path, payload: {"message": {"content": "Generated sample"}})
    enable(client, headers, "coach")
    assert client.post("/api/coach/chat", json={"message": "One-time question"}, headers=headers).status_code == 200
    with connect() as db:
        assert db.execute("SELECT count(*) FROM coaching_messages").fetchone()[0] == 0
    enable(client, headers, "ai_memory")
    assert client.post("/api/coach/chat", json={"message": "Remember this question"}, headers=headers).status_code == 200
    assert "Remember this question" in client.get("/api/coach/export", headers=headers).json()["jsonl"]
    vectors = {f"user_memory_{owner_id}", "user_memory_999"}
    (tmp_path / "chroma").mkdir()
    from app import privacy
    monkeypatch.setattr(privacy, "chroma_client", lambda: SimpleNamespace(
        list_collections=lambda **kwargs: list(vectors), delete_collection=vectors.remove,
    ))
    assert client.put("/api/privacy/ai_memory", headers=headers, json={
        "enabled": False, "revision": 1,
    }).status_code == 200
    assert vectors == {"user_memory_999"}
    assert not client.get("/api/coach/export", headers=headers).json()["jsonl"]


def test_vector_cleanup_failure_does_not_prevent_withdrawal(accounts, monkeypatch):
    client, (owner_id, headers), _ = accounts
    from fastapi import HTTPException
    from app import privacy
    from app.database import connect
    from app.retention import expire

    enable(client, headers, "ai_memory")

    def unavailable(_):
        raise HTTPException(503, "Test vector store unavailable")

    monkeypatch.setattr(privacy, "remove_vectors", unavailable)
    response = client.put("/api/privacy/ai_memory", headers=headers, json={
        "enabled": False, "revision": 1,
    })
    assert response.json() == {"enabled": False, "revision": 2, "cleanup_pending": True}
    assert not client.get("/api/privacy", headers=headers).json()["ai_memory"]["enabled"]
    with connect() as db:
        assert db.execute("SELECT user_id FROM pending_vector_cleanup").fetchone()[0] == owner_id
    removed = []
    monkeypatch.setattr(privacy, "remove_vectors", removed.append)
    expire()
    assert removed == [owner_id]
    with connect() as db:
        assert db.execute("SELECT count(*) FROM pending_vector_cleanup").fetchone()[0] == 0


def test_delete_account_preserves_other_owner_and_old_token_cannot_reconnect(accounts, tmp_path, monkeypatch):
    client, (admin_id, admin), member = accounts
    friend_id, friend = member()
    from app.database import connect

    enable(client, friend, "readiness", "squads")
    enable(client, admin, "squads")
    squad = client.post("/api/squads", headers=friend, json={"name": "Shared group"}).json()
    assert client.post("/api/squads/join", headers=admin, json={"invite_code": squad["invite_code"]}).status_code == 200
    assert client.post("/api/readiness", headers=friend, json={
        "date": "2026-12-07", "energy_1_to_10": 6,
    }).status_code == 201
    for owner_id in (admin_id, friend_id):
        for store in ("photos", "generated_images"):
            folder = tmp_path / store / str(owner_id)
            folder.mkdir(parents=True)
            (folder / "sample.png").write_bytes(b"test")
    vectors = {f"user_memory_{admin_id}", f"user_memory_{friend_id}"}
    (tmp_path / "chroma").mkdir()
    from app import privacy
    monkeypatch.setattr(privacy, "chroma_client", lambda: SimpleNamespace(
        list_collections=lambda **kwargs: list(vectors), delete_collection=vectors.remove,
    ))
    response = client.get("/api/export/archive.zip", headers=friend)
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    backup = json.loads(archive.read("backup.json"))["data"]
    assert [row["id"] for row in backup["users"]] == [friend_id]
    assert "password_hash" not in backup["users"][0]
    assert backup["readiness_logs"][0]["user_id"] == friend_id
    assert "photos/sample.png" in archive.namelist()
    assert client.request("DELETE", "/api/privacy/account", headers=friend, json={
        "password": "test member password 123",
    }).status_code == 200
    assert vectors == {f"user_memory_{admin_id}"}
    assert (tmp_path / "photos" / str(admin_id) / "sample.png").is_file()
    assert not (tmp_path / "photos" / str(friend_id)).exists()
    assert not (tmp_path / "generated_images" / str(friend_id)).exists()
    with connect() as db:
        assert db.execute("SELECT count(*) FROM readiness_logs WHERE user_id=?", (friend_id,)).fetchone()[0] == 0
        assert db.execute("SELECT created_by_user_id FROM squads WHERE id=?", (squad["id"],)).fetchone()[0] == admin_id
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    new_id, _ = member()
    assert new_id != friend_id
    assert client.get("/api/auth/me", headers=friend).status_code == 401
    assert client.get("/api/auth/me", headers=admin).status_code == 200


def test_retention_purges_expired_records_and_only_managed_backups(accounts, tmp_path, monkeypatch):
    from app.database import connect
    from app.retention import expire

    _, (owner_id, _), _ = accounts
    now = datetime(2026, 12, 7, tzinfo=UTC)
    folder = tmp_path / "backup"
    folder.mkdir()
    monkeypatch.setenv("ATHLETE_MANAGED_BACKUP_PATH", str(folder))
    expired = folder / "athlete-snapshot-20260801T000000Z.zip"
    keep = folder / "athlete-snapshot-20261206T000000Z.zip"
    export = folder / "athlete-archive.zip"
    for path in (expired, keep, export):
        path.touch()
        stamp = (now - timedelta(days=1 if path == keep else 40)).timestamp()
        os.utime(path, (stamp, stamp))
    with connect() as db:
        db.execute("INSERT INTO readiness_logs(user_id,date) VALUES(?,'2025-01-01'),(?,'2026-12-05')",
                   (owner_id, owner_id))
    expire(now)
    with connect() as db:
        assert [row[0] for row in db.execute("SELECT date FROM readiness_logs")] == ["2026-12-05"]
    assert not expired.exists()
    assert keep.exists() and export.exists()
