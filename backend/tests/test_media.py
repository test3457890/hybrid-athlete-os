import importlib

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
