import importlib

from fastapi.testclient import TestClient


def test_coach_sees_only_owner_history_and_labels_generated_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "coach.db"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "test admin password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import coach, main, seed
    importlib.reload(main)
    seed.seed()
    client = TestClient(main.app)
    admin = client.post("/api/auth/login", json={"username": "admin",
                         "password": "test admin password 123"}).json()
    ah = {"Authorization": f"Bearer {admin['access_token']}"}
    invite = client.post("/api/auth/invites", headers=ah).json()["invite_code"]
    member = client.post("/api/auth/register", json={"username": "friend",
                         "password": "test member password 123", "invite_code": invite}).json()
    mh = {"Authorization": f"Bearer {member['access_token']}"}
    admin_exercise = client.get("/api/exercises", headers=ah).json()[0]
    workout = client.post("/api/workouts", headers=ah,
                          json={"date": "2026-12-06", "split_type": "private upper"}).json()["id"]
    client.post(f"/api/workouts/{workout}/sets", headers=ah, json={
        "exercise_id": admin_exercise["id"], "weight": 20, "reps": 10,
    })
    client.post(f"/api/workouts/{workout}/complete", headers=ah)
    prompts = []

    def fake_model(path, payload):
        prompts.append(payload["messages"][0]["content"])
        return {"message": {"content": "Generated test answer"}}

    monkeypatch.setattr(coach, "ollama", fake_model)
    admin_answer = client.post("/api/coach/chat", headers=ah,
                               json={"message": "How was the workout?"}).json()
    member_answer = client.post("/api/coach/chat", headers=mh,
                                json={"message": "How was the workout?"}).json()
    assert admin_answer["source"] == member_answer["source"] == "generated_by_local_model"
    assert "private upper" in prompts[0]
    assert "private upper" not in prompts[1]
    assert client.get("/api/coach/export", headers=mh).json()["format"] == "alpaca"
