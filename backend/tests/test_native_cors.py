import pytest
from fastapi.testclient import TestClient


def test_native_webview_origins_are_explicit(tmp_path, monkeypatch):
    monkeypatch.setenv('ATHLETE_DB_PATH', str(tmp_path / 'native.db'))
    monkeypatch.setenv('ATHLETE_JWT_SECRET', 'testing-only-secret-at-least-thirty-two-characters')
    monkeypatch.setenv('ATHLETE_NATIVE_ORIGINS', 'capacitor://localhost,http://localhost')
    from app.main import create_app
    client = TestClient(create_app())
    for origin in ('capacitor://localhost', 'http://localhost'):
        response = client.options('/api/auth/login', headers={
            'Origin': origin, 'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'authorization,content-type',
        })
        assert response.status_code == 200
        assert response.headers['access-control-allow-origin'] == origin
    other = client.options('/api/auth/login', headers={
        'Origin': 'https://unexpected.example', 'Access-Control-Request-Method': 'POST',
    })
    assert other.headers.get('access-control-allow-origin') is None
    monkeypatch.setenv('ATHLETE_NATIVE_ORIGINS', '*')
    with pytest.raises(RuntimeError, match='ATHLETE_NATIVE_ORIGINS'):
        create_app()
