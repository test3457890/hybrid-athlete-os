from conftest import enable
import importlib

from fastapi.testclient import TestClient
from app.nutrition import allergen_flags


def test_allergen_isolation_and_fueling(tmp_path, monkeypatch):
    assert allergen_flags("coconut milk, eggs", ["dairy", "tree nuts"]) == []
    assert allergen_flags("coconut milk, whey", ["dairy"]) == ["dairy"]
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "test.sqlite"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "admin test password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen,soy")
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    c = TestClient(main.app)
    admin = c.post("/api/auth/login", json={"username": "admin", "password": "admin test password 123"}).json()
    ah = {"Authorization": f"Bearer {admin['access_token']}"}
    invite = c.post("/api/auth/invites", headers=ah).json()["invite_code"]
    member = c.post("/api/auth/register", json={"username": "friend", "password": "member test password 123",
                                                "invite_code": invite, "blocked_allergens": ["sesame"]}).json()
    mh = {"Authorization": f"Bearer {member['access_token']}"}
    food = {"date": "2026-12-06", "meal_name": "Sample", "ingredients": "tofu and rice",
            "label_checked": True, "calories": 300}
    enable(c, ah, "nutrition")
    enable(c, mh, "nutrition")
    assert c.post("/api/nutrition/food", headers=ah, json=food).status_code == 422
    assert c.post("/api/nutrition/food", headers=mh, json=food).status_code == 201
    offline_food = {**food, "client_entry_id": "offline-food-0001"}
    first = c.post("/api/nutrition/food", headers=mh, json=offline_food)
    replay = c.post("/api/nutrition/food", headers=mh, json=offline_food)
    assert first.json()["id"] == replay.json()["id"]
    assert replay.json()["duplicate"] is True
    assert c.get("/api/nutrition/food", headers=mh).json()[0]["ingredients_text"] == "tofu and rice"
    assert c.get("/api/nutrition/food", headers=ah).json() == []
    assert c.post("/api/nutrition/food", headers=mh,
                  json={**food, "label_checked": False}).status_code == 422
    basic = c.post("/api/nutrition/fueling", headers=ah,
                   json={"event_date": "2026-12-07", "event_type": "hike", "duration_mins": 120}).json()
    ruck = c.post("/api/nutrition/fueling", headers=ah,
                  json={"event_date": "2026-12-07", "event_type": "ruck", "duration_mins": 120,
                        "is_ruck": True}).json()
    assert basic["timeline"]["water_ml_per_hour_range"] == [500, 750]
    assert ruck["timeline"]["water_ml_per_hour_range"] == [600, 900]
    assert c.get("/api/nutrition/fueling", headers=mh).json() == []
    week = c.get("/api/nutrition/week", headers=ah).json()
    assert week["targets_generated"] is False
    assert c.put("/api/nutrition/targets", headers=ah,
                 json={"daily_calorie_target": 2500, "daily_protein_target": 150}).status_code == 200
    week = c.get("/api/nutrition/week", headers=ah).json()
    assert week["targets_generated"] is True
    assert all(day["suggested_calories"] >= 2500 for day in week["days"])
    assert c.post("/api/nutrition/shopping-list", headers=mh, json={
        "preset_ids": [c.get("/api/nutrition/presets", headers=ah).json()[0]["id"]]
    }).status_code == 404
