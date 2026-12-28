from conftest import enable
import importlib
import io
import zipfile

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
    enable(c, headers, "readiness")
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
    my_images = tmp_path / "photos" / str(backup["data"]["users"][0]["id"])
    my_images.mkdir(parents=True)
    (my_images / "mine.png").write_bytes(b"example image bytes")
    other_images = tmp_path / "photos" / "9999"
    other_images.mkdir()
    (other_images / "private.png").write_bytes(b"another account")
    archive_response = c.get("/api/export/archive.zip", headers=headers)
    with zipfile.ZipFile(io.BytesIO(archive_response.content)) as archive:
        assert "backup.json" in archive.namelist()
        assert "photos/mine.png" in archive.namelist()
        assert "photos/private.png" not in archive.namelist()
    imported = c.post("/api/readiness/import-csv", headers=headers,
                      content=b"date,energy_1_to_10,rhr_7d\n2026-12-09,5,62\n")
    assert imported.json()["imported"] == 1


def test_garmin_preview_requires_auth_and_does_not_persist_key(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "garmin.db"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "test admin password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed, wearables
    importlib.reload(main)
    seed.seed()
    c = TestClient(main.app)
    body = {"api_key": "example-key-never-store", "date": "2026-12-06"}
    assert c.post("/api/wearables/garmin/preview", json=body).status_code in (401, 403)
    monkeypatch.setattr(wearables, "garmin_preview", lambda key, day: {"daily_summary": []})
    token = c.post("/api/auth/login", json={
        "username": "admin", "password": "test admin password 123"
    }).json()["access_token"]
    enable(c, {"Authorization": f"Bearer {token}"}, "wearables")
    result = c.post("/api/wearables/garmin/preview", json=body,
                    headers={"Authorization": f"Bearer {token}"})
    assert result.json()["saved_to_readiness"] is False
    assert len(c.get("/api/readiness", headers={"Authorization": f"Bearer {token}"}).json()) == 0
    assert body["api_key"].encode() not in (tmp_path / "garmin.db").read_bytes()


def test_offline_replay_does_not_duplicate_checkin(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "offline.db"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "test admin password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    c = TestClient(main.app)
    token = c.post("/api/auth/login", json={"username": "admin",
                        "password": "test admin password 123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    entry = {"date": "2026-12-06", "energy_1_to_10": 6,
             "client_entry_id": "offline-test-entry-001"}
    enable(c, headers, "readiness")
    first = c.post("/api/readiness", headers=headers, json=entry)
    replay = c.post("/api/readiness", headers=headers, json=entry)
    assert first.status_code == replay.status_code == 201
    assert first.json()["id"] == replay.json()["id"]
    assert replay.json()["duplicate"] is True
    assert len(c.get("/api/readiness", headers=headers).json()) == 1


def test_readiness_summary_and_csv_export(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "summary.db"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", "test admin password 123")
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed
    importlib.reload(main)
    seed.seed()
    c = TestClient(main.app)
    token = c.post("/api/auth/login", json={"username": "admin", "password": "test admin password 123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    enable(c, headers, "readiness")

    empty_response = c.get("/api/readiness/summary", headers=headers)
    assert empty_response.headers["cache-control"] == "no-store"
    empty = empty_response.json()
    assert empty["entry_count"] == 0 and empty["rhr_baseline_ready"] is False
    assert "not medical advice" in empty["disclaimer"].lower()

    for day in range(1, 4):
        assert c.post("/api/readiness", headers=headers, json={
            "date": f"2026-12-{day:02d}", "rhr_7d": 58, "energy_1_to_10": 6,
            "activity_tags": ["=SUM(A1:A2)"],
        }).status_code == 201
    partial = c.get("/api/readiness/summary", headers=headers).json()
    assert partial["entry_count"] == 3 and partial["rhr_baseline_ready"] is False
    assert partial["missing_optional_fields"]["body_battery"] == 3
    assert any("not yet available" in msg for msg in partial["incomplete_data_explanations"])

    for day in range(4, 8):
        assert c.post("/api/readiness", headers=headers, json={
            "date": f"2026-12-{day:02d}", "rhr_7d": 58, "body_battery": 75, "sleep_score": 82, "energy_1_to_10": 7,
        }).status_code == 201
    complete = c.get("/api/readiness/summary", headers=headers).json()
    assert complete["rhr_baseline_ready"] is True
    assert complete["rhr_baseline_days_present"] == 7

    csv_resp = c.get("/api/readiness/export.csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "readiness-checkins.csv" in csv_resp.headers["content-disposition"]
    assert csv_resp.headers["cache-control"] == "no-store"
    lines = csv_resp.text.splitlines()
    assert lines[0] == "date,source_provider,rhr_7d,body_battery,sleep_score,energy_1_to_10,activity_tags,alert_status"
    assert len(lines) == 8
    assert "2026-12-01" in csv_resp.text and "manual" in csv_resp.text
    assert c.get("/api/readiness/export.csv").status_code in (401, 403)
    assert c.get("/api/readiness/summary").status_code in (401, 403)

    # Seven historical measurements do not establish a baseline for a later window.
    for _ in range(7):
        assert c.post("/api/readiness", headers=headers, json={
            "date": "2026-12-28", "rhr_7d": 58, "energy_1_to_10": 6,
        }).status_code == 201
    later = c.get("/api/readiness/summary", headers=headers).json()
    assert later["rhr_entries_present"] == 14
    assert later["rhr_baseline_days_present"] == 1
    assert later["rhr_baseline_ready"] is False
