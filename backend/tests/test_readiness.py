import importlib

from fastapi.testclient import TestClient


def test_readiness_and_private_backup(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "readiness.db"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "test admin password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    c = TestClient(main.app)
    token = c.post("/api/auth/login", json={"username": "admin", "password": "test admin password 123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    for day in range(1, 8):
        result = c.post("/api/readiness", headers=headers, json={
            "date": f"2026-12-{day:02d}", "rhr_7d": 60, "energy_1_to_10": 7,
        })
        assert result.status_code == 201
    elevated = c.post("/api/readiness", headers=headers, json={
        "date": "2026-12-08", "rhr_7d": 65, "body_battery": 39, "energy_1_to_10": 3,
    })
    assert set(elevated.json()["alert_reasons"]) == {"low_body_battery", "elevated_resting_heart_rate"}
    backup = c.get("/api/export/backup", headers=headers).json()
    assert backup["format"] == "hybrid-athlete-os-v1"
    assert "password_hash" not in backup["data"]["users"][0]
    assert len(backup["data"]["readiness_logs"]) == 8
    assert c.get("/api/export/backup").status_code in (401, 403)
    imported = c.post("/api/readiness/import-csv", headers=headers,
                      content=b"date,energy_1_to_10,rhr_7d\n2026-12-09,5,62\n")
    assert imported.json()["imported"] == 1
