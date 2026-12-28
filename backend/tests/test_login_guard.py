import importlib

import pytest
from fastapi.testclient import TestClient

from app.login_guard import LoginGuard

PASSWORD = "synthetic admin password 123"


@pytest.fixture
def app_client(tmp_path, monkeypatch):
    monkeypatch.setenv("ATHLETE_DB_PATH", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("ATHLETE_JWT_SECRET", "testing-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("ATHLETE_ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setenv("ATHLETE_ADMIN_ALLERGENS", "example-allergen")
    from app import main, seed

    importlib.reload(main)
    seed.seed()
    return main, TestClient(main.app)


def login(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_repeated_failures_lock_the_name_even_for_the_correct_password(app_client):
    _, client = app_client
    for _ in range(5):
        assert login(client, "admin", "wrong synthetic password").status_code == 401
    # Case variants address the same NOCASE account and share the same counter.
    blocked = login(client, "ADMIN", PASSWORD)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert "access_token" not in blocked.text


def test_success_resets_the_counter(app_client):
    _, client = app_client
    for _ in range(4):
        assert login(client, "admin", "wrong synthetic password").status_code == 401
    assert login(client, "admin", PASSWORD).status_code == 200
    for _ in range(4):
        assert login(client, "admin", "wrong synthetic password").status_code == 401
    assert login(client, "admin", PASSWORD).status_code == 200


def test_unknown_names_are_hashed_and_limited_like_real_ones(app_client, monkeypatch):
    main, client = app_client
    checked = []
    original = main.passwords.verify
    monkeypatch.setattr(main.passwords, "verify",
                        lambda password, stored: checked.append(stored) or original(password, stored))
    assert login(client, "nobody_here", "wrong synthetic password").status_code == 401
    assert checked and checked[0].startswith("$argon2")
    for _ in range(4):
        login(client, "nobody_here", "wrong synthetic password")
    assert login(client, "nobody_here", "wrong synthetic password").status_code == 429


def test_lock_expires_and_memory_stays_bounded():
    now = [1000.0]
    guard = LoginGuard(failures=2, window_seconds=60, max_names=3, clock=lambda: now[0])
    guard.failure("a")
    guard.failure("a")
    assert guard.retry_after("A") == 61
    now[0] += 61
    assert guard.retry_after("a") == 0
    for name in ("b", "c", "d", "e", "f"):
        guard.failure(name)
    assert len(guard._attempts) <= 3
