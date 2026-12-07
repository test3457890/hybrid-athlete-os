"""Free/Pro entitlements and optional Stripe web billing.

Native app-store purchases are intentionally unavailable until platform accounts,
receipt verification, and store review are configured.
"""
import os
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .database import connect

FREE_AI_PER_WEEK = 10
SUGGESTED_MONTHLY_USD = '7.99'
SUGGESTED_YEARLY_USD = '59.99'


class CheckoutChoice(BaseModel):
    interval: str = Field(pattern=r'^(monthly|yearly)$')


def configured():
    keys = ('ATHLETE_STRIPE_SECRET_KEY', 'ATHLETE_STRIPE_WEBHOOK_SECRET',
            'ATHLETE_STRIPE_PRICE_MONTHLY', 'ATHLETE_STRIPE_PRICE_YEARLY', 'ATHLETE_WEB_ORIGIN')
    return all(os.environ.get(key) for key in keys) and os.environ[keys[0]].startswith("sk_test_")


def web_origin():
    origin = os.environ.get('ATHLETE_WEB_ORIGIN', '').rstrip('/')
    parsed = urlparse(origin)
    if (parsed.scheme != 'https' and not (parsed.scheme == 'http' and
        parsed.hostname in ('localhost', '127.0.0.1'))) or parsed.path or parsed.query or parsed.fragment:
        raise HTTPException(503, 'Configure an HTTPS web origin for billing')
    return origin


def tier(db, user_id):
    row = db.execute('SELECT status,price_id,current_period_end FROM subscriptions WHERE user_id=?',
                     (user_id,)).fetchone()
    prices = {value for key in ('ATHLETE_STRIPE_PRICE_MONTHLY', 'ATHLETE_STRIPE_PRICE_YEARLY')
              if (value := os.environ.get(key))}
    if (row and prices and row['status'] in ('active', 'trialing') and row['price_id'] in prices and
            row['current_period_end'] is not None and
            row['current_period_end'] > datetime.now(UTC).timestamp()):
        return 'pro'
    return 'free'


def reserve_coach_request(user_id):
    today = datetime.now(UTC).date()
    week = (today - timedelta(days=today.weekday())).isoformat()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if tier(db, user_id) == 'pro':
            return None
        db.execute('INSERT OR IGNORE INTO ai_usage(user_id,week_start) VALUES(?,?)', (user_id, week))
        used = db.execute('SELECT requests FROM ai_usage WHERE user_id=? AND week_start=?',
                          (user_id, week)).fetchone()[0]
        if used >= FREE_AI_PER_WEEK:
            raise HTTPException(429, f'Free plan includes {FREE_AI_PER_WEEK} coach messages each week')
        db.execute('UPDATE ai_usage SET requests=requests+1 WHERE user_id=? AND week_start=?', (user_id, week))
    return week


def release_coach_request(user_id, week):
    if week:
        with connect() as db:
            db.execute('UPDATE ai_usage SET requests=max(0,requests-1) WHERE user_id=? AND week_start=?',
                       (user_id, week))


def stripe_client():
    try:
        import stripe
    except ImportError:
        raise HTTPException(503, 'Install the optional billing dependency') from None
    stripe.api_key = os.environ['ATHLETE_STRIPE_SECRET_KEY']
    return stripe


def mount(app, current_user):
    @app.get('/api/plans')
    def plans(user=Depends(current_user)):
        with connect() as db:
            level = tier(db, user['id'])
            today = datetime.now(UTC).date()
            week = (today - timedelta(days=today.weekday())).isoformat()
            used = db.execute('SELECT requests FROM ai_usage WHERE user_id=? AND week_start=?',
                              (user['id'], week)).fetchone()
        return {'tier': level, 'billing_available': configured(),
                'suggested_price_usd': {'monthly': SUGGESTED_MONTHLY_USD, 'yearly': SUGGESTED_YEARLY_USD},
                'free_coach_messages_per_week': FREE_AI_PER_WEEK,
                'free_coach_messages_used': used['requests'] if used else 0,
                'features': {'free': ['Unlimited workout and food logs', 'Allergen checks and backups',
                                      'Live on-device movement preview', '10 local AI coach messages weekly'],
                             'pro': ['Everything in Free', 'Unlimited local AI coach messages',
                                     'On-device movement review of selected videos']}}

    @app.post('/api/plans/checkout')
    def checkout(choice: CheckoutChoice, user=Depends(current_user)):
        if not configured():
            raise HTTPException(503, 'Web billing is not configured yet')
        with connect() as db:
            current = db.execute('SELECT customer_id FROM subscriptions WHERE user_id=?', (user['id'],)).fetchone()
            if tier(db, user['id']) == 'pro':
                raise HTTPException(409, 'Already subscribed; use the billing portal')
        stripe = stripe_client()
        price = os.environ['ATHLETE_STRIPE_PRICE_MONTHLY' if choice.interval == 'monthly'
                           else 'ATHLETE_STRIPE_PRICE_YEARLY']
        origin = web_origin()
        args = dict(mode='subscription', line_items=[{'price': price, 'quantity': 1}],
                    client_reference_id=str(user['id']),
                    subscription_data={'metadata': {'athlete_user_id': str(user['id'])}},
                    success_url=origin + '/?billing=success', cancel_url=origin + '/?billing=cancel')
        if current and current['customer_id']:
            args['customer'] = current['customer_id']
        try:
            session = stripe.checkout.Session.create(**args)
        except stripe.error.StripeError:
            raise HTTPException(502, 'Billing provider unavailable') from None
        return {'url': session.url}

    @app.post('/api/plans/portal')
    def portal(user=Depends(current_user)):
        if not configured():
            raise HTTPException(503, 'Web billing is not configured yet')
        with connect() as db:
            row = db.execute('SELECT customer_id FROM subscriptions WHERE user_id=?', (user['id'],)).fetchone()
        if not row or not row['customer_id']:
            raise HTTPException(404, 'No web billing account found')
        stripe = stripe_client()
        try:
            session = stripe.billing_portal.Session.create(customer=row['customer_id'], return_url=web_origin())
        except stripe.error.StripeError:
            raise HTTPException(502, 'Billing provider unavailable') from None
        return {'url': session.url}

    @app.post('/api/plans/stripe/webhook')
    async def stripe_webhook(request: Request):
        secret = os.environ.get('ATHLETE_STRIPE_WEBHOOK_SECRET')
        if not configured():
            raise HTTPException(503, 'Web billing is not configured')
        raw = await request.body()
        if not raw or len(raw) > 100_000:
            raise HTTPException(413, 'Invalid webhook size')
        stripe = stripe_client()
        try:
            event = stripe.Webhook.construct_event(raw, request.headers.get('stripe-signature', ''), secret)
        except (ValueError, stripe.error.SignatureVerificationError):
            raise HTTPException(400, 'Invalid webhook signature') from None
        if event.get('livemode'):
            raise HTTPException(400, 'Live billing is disabled')
        kind = event['type']
        obj = event['data']['object']
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if kind == 'checkout.session.completed' and obj.get('mode') == 'subscription':
                user_id = obj.get('client_reference_id')
                customer = obj.get('customer')
                if user_id and str(user_id).isdigit() and customer and db.execute(
                    'SELECT 1 FROM users WHERE id=?', (int(user_id),)).fetchone():
                    db.execute('''INSERT INTO subscriptions(user_id,customer_id) VALUES(?,?)
                                  ON CONFLICT(user_id) DO NOTHING''',
                               (int(user_id), customer))
            elif kind in ('customer.subscription.created', 'customer.subscription.updated',
                          'customer.subscription.deleted'):
                user_id = (obj.get('metadata') or {}).get('athlete_user_id')
                if not user_id or not str(user_id).isdigit():
                    return {'received': True}
                user_id = int(user_id)
                if not db.execute('SELECT 1 FROM users WHERE id=?', (user_id,)).fetchone():
                    return {'received': True}
                customer = obj.get('customer')
                subscription = obj.get('id')
                items = (obj.get('items') or {}).get('data') or []
                first = items[0] if items else {}
                price_id = (first.get('price') or {}).get('id')
                period_end = first.get('current_period_end') or obj.get('current_period_end')
                if not customer or not subscription:
                    raise HTTPException(422, 'Invalid subscription event')
                existing = db.execute('SELECT customer_id,last_event_created FROM subscriptions WHERE user_id=?',
                                      (user_id,)).fetchone()
                if existing and existing['customer_id'] not in (None, customer):
                    raise HTTPException(409, 'Billing customer mismatch')
                if existing and event['created'] < existing['last_event_created']:
                    return {'received': True}
                db.execute('''INSERT INTO subscriptions(user_id,customer_id,subscription_id,status,price_id,current_period_end,last_event_created)
                              VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                              customer_id=excluded.customer_id, subscription_id=excluded.subscription_id,
                              status=excluded.status,price_id=excluded.price_id,
                              current_period_end=excluded.current_period_end,
                              last_event_created=excluded.last_event_created, updated_at=CURRENT_TIMESTAMP''',
                           (user_id, customer, subscription, obj.get('status', 'pending'), price_id,
                            period_end, event['created']))
        return {'received': True}
