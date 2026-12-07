from conftest import enable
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
    enable(c, ah, "squads")
    enable(c, mh, "squads", "coach")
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
    event = c.post(f"/api/squads/{squad['id']}/events", headers=ah, json={
        "title": "Weekend hike", "event_date": "2026-12-07", "event_type": "hike",
    })
    assert event.status_code == 201
    assert c.get(f"/api/squads/{squad['id']}/events", headers=mh).json()[0]["title"] == "Weekend hike"
    assert c.get(f"/api/squads/{squad['id']}/leaderboard", headers=mh).json()[0]["username"] == "admin"
    from app import coach
    system_prompts = []

    def fake_model(path, payload):
        system_prompts.append(payload["messages"][0]["content"])
        return {"message": {"content": "Generated group session"}}

    monkeypatch.setattr(coach, "ollama", fake_model)
    group = c.post(f"/api/squads/{squad['id']}/coach", headers=mh,
                   json={"goal": "Plan a group hike"}).json()
    assert group["source"] == "generated_by_local_model"
    assert "body_battery" not in system_prompts[0]
    assert '"name": "member"' not in system_prompts[0]  # this member did not opt in
    assert c.post("/api/workouts", json={"date": "2026-12-06", "split_type": "upper",
                                          "squad_id": 99999}, headers=mh).status_code == 403
    offline = {"date": "2026-12-06", "split_type": "upper", "exercise_name": "Push-Up",
               "category": "upper", "weight": 0, "reps": 12, "client_entry_id": "offline-workout-0001"}
    saved = c.post("/api/workouts/offline", headers=mh, json=offline)
    replay = c.post("/api/workouts/offline", headers=mh, json=offline)
    assert saved.status_code == replay.status_code == 201
    assert saved.json()["id"] == replay.json()["id"]
    assert len(c.get("/api/workouts", headers=mh).json()) == 1
    session_payload = {"date": "2026-12-07", "split_type": "upper", "client_entry_id": "offline-session-00001",
                       "sets": [{"exercise_name": "Row", "category": "upper", "weight": 30, "reps": 10},
                                {"exercise_name": "Row", "category": "upper", "weight": 35, "reps": 8},
                                {"exercise_name": "Push-Up", "category": "upper", "weight": 0, "reps": 12}]}
    logged = c.post("/api/workouts/offline-session", headers=mh, json=session_payload)
    repeated = c.post("/api/workouts/offline-session", headers=mh, json=session_payload)
    assert logged.status_code == repeated.status_code == 201
    assert logged.json()["sets"] == 3
    assert repeated.json()["id"] == logged.json()["id"] and repeated.json()["duplicate"] is True
    from app.database import connect
    with connect() as db:
        sets = db.execute("SELECT set_number FROM workout_sets WHERE session_id=? ORDER BY id",
                          (logged.json()["id"],)).fetchall()
    assert [entry[0] for entry in sets] == [1, 2, 1]
    assert len(c.get("/api/workouts", headers=mh).json()) == 2
