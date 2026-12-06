import importlib

from fastapi.testclient import TestClient


def test_workout_diff_and_friend_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "testing-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "testing password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    c = TestClient(main.app)
    admin = c.post("/api/auth/login", json={"username": "admin", "password": "testing password 123"}).json()
    ah = {"Authorization": f"Bearer {admin['access_token']}"}
    invite = c.post("/api/auth/invites", headers=ah).json()["invite_code"]
    member = c.post("/api/auth/register", json={"username": "member", "password": "testing member password 123",
                                                 "invite_code": invite}).json()
    mh = {"Authorization": f"Bearer {member['access_token']}"}
    exercise = c.get("/api/exercises", headers=ah).json()[0]
    squad = c.post("/api/squads", json={"name": "Training friends"}, headers=ah).json()
    assert c.post("/api/squads/join", json={"invite_code": squad["invite_code"]}, headers=mh).status_code == 200

    def log(weight):
        session = c.post("/api/workouts", json={"date": "2026-12-06", "split_type": "upper", "squad_id": squad["id"]}, headers=ah).json()["id"]
        assert c.post(f"/api/workouts/{session}/sets", json={
            "exercise_id": exercise["id"], "weight": weight, "reps": 10}, headers=mh).status_code == 404
        assert c.post(f"/api/workouts/{session}/sets", json={
            "exercise_id": exercise["id"], "weight": weight, "reps": 10}, headers=ah).status_code == 201
        return session, c.post(f"/api/workouts/{session}/complete", headers=ah).json()

    first, _ = log(20)
    second, summary = log(25)
    assert summary["deltas"][0]["volume_delta"] == 50
    assert summary["deltas"][0]["max_weight_delta"] == 5
    assert c.post(f"/api/workouts/{first}/sets", json={
        "exercise_id": exercise["id"], "weight": 30, "reps": 10}, headers=ah).status_code == 409
    assert c.get("/api/workouts", headers=mh).json() == []
    assert c.get(f"/api/squads/{squad['id']}/feed", headers=mh).json() == []
    c.put(f"/api/squads/{squad['id']}/sharing", json={"share_workouts": True}, headers=ah)
    feed = c.get(f"/api/squads/{squad['id']}/feed", headers=mh).json()
    assert len(feed) == 2
    assert set(feed[0]) == {"username", "date", "split_type"}
    assert c.post("/api/workouts", json={"date": "2026-12-06", "split_type": "upper",
                                          "squad_id": 99999}, headers=mh).status_code == 403
