from conftest import enable
import importlib
import base64
import json

from fastapi.testclient import TestClient


def test_generated_image_is_account_private(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "media.db"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "test admin password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    client = TestClient(main.app)
    admin = client.post("/api/auth/login", json={"username": "admin",
                         "password": "test admin password 123"}).json()
    ah = {"Authorization": f"Bearer {admin['access_token']}"}
    code = client.post("/api/auth/invites", headers=ah).json()["invite_code"]
    friend = client.post("/api/auth/register", json={
        "username": "friend", "password": "test friend password 123", "invite_code": code,
    }).json()
    fh = {"Authorization": f"Bearer {friend['access_token']}"}
    image_id = "a" * 64
    path = tmp_path / "generated_images" / str(admin["user"]["id"])
    path.mkdir(parents=True)
    (path / f"{image_id}.png").write_bytes(b"\x89PNG\r\n\x1a\nprivate")
    assert client.get(f"/api/visuals/{image_id}", headers=ah).status_code == 200
    assert client.get(f"/api/visuals/{image_id}", headers=fh).status_code == 404
    from app import media
    picture = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 20).decode()
    monkeypatch.setattr(media, "ollama", lambda path, body: {"message": {"content": '[]'}})
    enable(client, ah, "photos")
    response = client.post("/api/nutrition/photo-scan", json={"image_base64": picture}, headers=ah)
    assert response.status_code == 503
    with media.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM photo_food_scans").fetchone()[0] == 0
    monkeypatch.setattr(media, "ollama", lambda path, body: {"message": {"content": json.dumps({
        "items": ["white rice"], "calories_min": 150, "calories_max": 250,
        "fluid_ml": 0, "protein_g": 3, "carbs_g": 40, "fat_g": 0,
    })}})
    response = client.post("/api/nutrition/photo-scan", json={"image_base64": picture}, headers=ah)
    assert response.status_code == 200 and response.json()["requires_label_check"] is True
