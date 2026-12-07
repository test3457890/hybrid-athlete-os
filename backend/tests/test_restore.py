from conftest import enable
import importlib

from fastapi.testclient import TestClient


def test_personal_restore_remaps_ids_and_rejects_repeat_or_unsafe_food(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "restore-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "testing admin password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "peanuts")
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "old.sqlite"))
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    client = TestClient(main.app)
    def auth():
        token = client.post("/api/auth/login", json={"username": "admin", "password": "testing admin password 123"}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    headers = auth()
    enable(client, headers, "readiness", "nutrition")
    exercise = client.get("/api/exercises", headers=headers).json()[0]
    session = client.post("/api/workouts", headers=headers, json={"date": "2026-12-06", "split_type": "upper"}).json()["id"]
    client.post(f"/api/workouts/{session}/sets", headers=headers, json={"exercise_id": exercise["id"], "weight": 20, "reps": 10})
    client.post(f"/api/workouts/{session}/complete", headers=headers)
    assert client.post("/api/readiness", headers=headers, json={"date": "2026-12-06", "energy_1_to_10": 7}).status_code == 201
    backup = client.get("/api/export/backup", headers=headers).json()

    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "new.sqlite"))
    seed.seed()
    clean = TestClient(main.app)
    token = clean.post("/api/auth/login", json={"username": "admin", "password": "testing admin password 123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    enable(clean, headers, "readiness", "nutrition")
    assert clean.post("/api/import/personal-backup", json=backup).status_code in (401, 403)
    result = clean.post("/api/import/personal-backup", headers=headers, json=backup)
    assert result.status_code == 200, result.text
    assert result.json()["restored"]["workout_sets"] == 1
    restored = clean.get("/api/export/backup", headers=headers).json()["data"]
    assert len(restored["workout_sessions"]) == len(restored["workout_sets"]) == len(restored["readiness_logs"]) == 1
    assert restored["workout_sets"][0]["session_id"] == restored["workout_sessions"][0]["id"]
    assert clean.post("/api/import/personal-backup", headers=headers, json=backup).status_code == 409

    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "third.sqlite"))
    seed.seed()
    enable(clean, headers, "readiness", "nutrition")
    broken = dict(backup)
    broken["data"] = dict(backup["data"])
    broken["data"]["workout_sets"] = [{**backup["data"]["workout_sets"][0], "exercise_id": 999999}]
    result = clean.post("/api/import/personal-backup", headers=headers, json=broken)
    assert result.status_code == 422
    assert clean.get("/api/workouts", headers=headers).json() == []
    unsafe = dict(backup)
    unsafe["data"] = dict(backup["data"])
    unsafe["data"]["food_logs"] = [{"id": 500, "date": "2026-12-06", "meal_name": "Snack",
                                      "ingredients_text": "peanut butter", "label_checked": 1}]
    result = clean.post("/api/import/personal-backup", headers=headers, json=unsafe)
    assert result.status_code == 422
    assert clean.get("/api/workouts", headers=headers).json() == []
