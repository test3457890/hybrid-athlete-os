"""Membership checks must be enforced on the server, not by UI state."""
import sqlite3
import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient


@pytest.fixture
def member(tmp_path, monkeypatch):
    monkeypatch.setenv('ATHLETE_DB_PATH', str(tmp_path / 'members.db'))
    monkeypatch.setenv('ATHLETE_JWT_SECRET', 'testing-only-secret-at-least-thirty-two-characters')
    monkeypatch.setenv('ATHLETE_ADMIN_PASSWORD', 'secure test password 123')
    monkeypatch.setenv('ATHLETE_ADMIN_ALLERGENS', 'example-allergen')
    for name in ('ATHLETE_STRIPE_SECRET_KEY', 'ATHLETE_STRIPE_WEBHOOK_SECRET',
                 'ATHLETE_STRIPE_PRICE_MONTHLY', 'ATHLETE_STRIPE_PRICE_YEARLY', 'ATHLETE_WEB_ORIGIN'):
        monkeypatch.delenv(name, raising=False)
    from app.main import create_app
    from app.seed import seed
    seed()
    client = TestClient(create_app())
    login = client.post('/api/auth/login', json={'username': 'admin', 'password': 'secure test password 123'})
    assert login.status_code == 200
    headers = {'Authorization': 'Bearer ' + login.json()['access_token']}
    return client, headers, tmp_path / 'members.db'


def test_free_limits_and_unconfigured_checkout(member):
    from app.plans import reserve_coach_request
    client, headers, path = member
    info = client.get('/api/plans', headers=headers).json()
    assert info['tier'] == 'free' and not info['billing_available']
    assert client.post('/api/plans/checkout', json={'interval': 'monthly'}, headers=headers).status_code == 503
    assert client.post('/api/plans/checkout', json={'interval': 'weekly'}, headers=headers).status_code == 422
    assert client.post('/api/plans/stripe/webhook', content=b'{}').status_code == 503
    with sqlite3.connect(path) as db:
        user_id = db.execute('SELECT id FROM users WHERE username=?', ('admin',)).fetchone()[0]
    for _ in range(10):
        assert reserve_coach_request(user_id)
    with pytest.raises(HTTPException) as exc:
        reserve_coach_request(user_id)
    assert exc.value.status_code == 429
    assert client.get('/api/plans', headers=headers).json()['free_coach_messages_used'] == 10


def test_entitlement_requires_matching_provider_price(member, monkeypatch):
    from app.plans import tier
    _, _, path = member
    with sqlite3.connect(path) as db:
        user_id = db.execute('SELECT id FROM users WHERE username=?', ('admin',)).fetchone()[0]
        db.execute("INSERT INTO subscriptions(user_id,status,price_id,current_period_end) VALUES(?, 'active', ?, ?)",
                   (user_id, 'unexpected-price', int(time.time()) + 86400))
        db.commit()
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        assert tier(db, user_id) == 'free'
        monkeypatch.setenv('ATHLETE_STRIPE_PRICE_MONTHLY', 'approved-price')
        assert tier(db, user_id) == 'free'
        db.execute('UPDATE subscriptions SET price_id=? WHERE user_id=?', ('approved-price', user_id))
        assert tier(db, user_id) == 'pro'
        db.execute('UPDATE subscriptions SET current_period_end=? WHERE user_id=?', (int(time.time()) - 1, user_id))
        assert tier(db, user_id) == 'free'
