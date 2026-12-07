import asyncio
import contextlib
import hashlib
import logging
import json
import os
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from pydantic import BaseModel, Field
from pwdlib import PasswordHash

from .database import connect, initialize, next_account_id
from .login_guard import LoginGuard
from .privacy import optional_access, require

passwords = PasswordHash.recommended()
bearer = HTTPBearer()


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=12, max_length=256)


class Registration(Credentials):
    invite_code: str


class AllergenUpdate(BaseModel):
    blocked_allergens: list[str] = Field(min_length=1, max_length=30)
    confirm: bool


def public_user(row):
    return {
        "id": row["id"], "username": row["username"], "role": row["role"],
        "active_mode": row["active_mode"],
    }


def create_app():
    secret = os.environ.get("ATHLETE_JWT_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("Set ATHLETE_JWT_SECRET to a random string of at least 32 characters")
    initialize()
    from .retention import expire

    async def retention_worker():
        while True:
            try:
                await asyncio.to_thread(expire)
            except Exception:
                logging.getLogger("athlete.retention").error("Local retention pass failed. Check storage access.")
            await asyncio.sleep(24 * 60 * 60)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        worker = asyncio.create_task(retention_worker())
        try:
            yield
        finally:
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker

    app = FastAPI(title="Hybrid Athlete OS", version="0.1.0", lifespan=lifespan)
    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError):
        return JSONResponse(status_code=422, content={"detail": "Some request fields are invalid."})

    @app.middleware("http")
    async def no_api_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    native_origins = [origin.strip() for origin in os.environ.get('ATHLETE_NATIVE_ORIGINS', '').split(',')
                      if origin.strip()]
    allowed_native = {'capacitor://localhost', 'http://localhost'}
    if any(origin not in allowed_native for origin in native_origins):
        raise RuntimeError('ATHLETE_NATIVE_ORIGINS accepts only capacitor://localhost and http://localhost')
    if native_origins:
        app.add_middleware(CORSMiddleware, allow_origins=native_origins, allow_credentials=False,
                           allow_methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'],
                           allow_headers=['Authorization', 'Content-Type'])

    def current_user(auth: HTTPAuthorizationCredentials = Depends(bearer)):
        try:
            payload = jwt.decode(auth.credentials, secret, algorithms=["HS256"],
                                 options={"require": ["sub", "iat", "exp"]})
            user_id = int(payload["sub"])
        except (InvalidTokenError, KeyError, TypeError, ValueError):
            raise HTTPException(401, "Invalid or expired token") from None
        with connect() as db:
            row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            raise HTTPException(401, "Account unavailable")
        return public_user(row)

    def admin(user=Depends(current_user)):
        if user["role"] != "admin":
            raise HTTPException(403, "Admin access required")
        return user

    def token_for(row):
        now = datetime.now(UTC)
        token = jwt.encode({"sub": str(row["id"]), "iat": now,
                            "exp": now + timedelta(hours=8)}, secret, algorithm="HS256")
        return {"access_token": token, "token_type": "bearer", "user": public_user(row)}

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    login_guard = LoginGuard()
    # Unknown names still pay for one hash check so response time does not reveal which accounts exist.
    unknown_user_hash = passwords.hash(secrets.token_urlsafe(32))

    @app.post("/api/auth/login")
    def login(credentials: Credentials):
        retry = login_guard.retry_after(credentials.username)
        if retry:
            raise HTTPException(429, "Too many failed sign-in attempts. Try again later.",
                                headers={"Retry-After": str(retry)})
        with connect() as db:
            row = db.execute("SELECT * FROM users WHERE username=?", (credentials.username,)).fetchone()
        valid = passwords.verify(credentials.password, row["password_hash"] if row else unknown_user_hash)
        if not row or not valid:
            login_guard.failure(credentials.username)
            raise HTTPException(401, "Invalid credentials")
        login_guard.success(credentials.username)
        return token_for(row)

    @app.get("/api/auth/me")
    def me(user=Depends(current_user)):
        return user

    @app.get("/api/profile")
    def profile(user=Depends(current_user)):
        with connect() as db:
            row = db.execute("""SELECT username,role,active_mode,blocked_allergens_json,
                                 daily_calorie_target,daily_protein_target FROM users WHERE id=?""",
                             (user["id"],)).fetchone()
        result = dict(row)
        result["blocked_allergens"] = json.loads(result.pop("blocked_allergens_json"))
        return result

    allergen_access = optional_access(current_user, "allergens")

    @app.put("/api/profile/allergens")
    def update_allergens(item: AllergenUpdate, user=Depends(allergen_access)):
        if user["role"] == "admin":
            raise HTTPException(403, "Admin allergen shield is immutable")
        if not item.confirm:
            raise HTTPException(422, "Confirm the new blocked allergen list")
        allergens = sorted({value.strip().lower() for value in item.blocked_allergens if value.strip()})
        if not allergens or any(len(value) > 80 for value in allergens):
            raise HTTPException(422, "Invalid allergen list")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "allergens", user["privacy_revision"])
            db.execute("UPDATE users SET blocked_allergens_json=? WHERE id=?",
                       (json.dumps(allergens), user["id"]))
        return {"blocked_allergens": allergens}

    @app.post("/api/auth/invites", status_code=201)
    def create_invite(user=Depends(admin)):
        code = secrets.token_urlsafe(24)
        code_hash = hashlib.sha256(code.encode()).hexdigest()
        with connect() as db:
            db.execute("INSERT INTO registration_invites(code_hash,created_by_user_id) VALUES(?,?)",
                       (code_hash, user["id"]))
        return {"invite_code": code}

    @app.post("/api/auth/register", status_code=201)
    def register(registration: Registration):
        code_hash = hashlib.sha256(registration.invite_code.encode()).hexdigest()
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            invite = db.execute("SELECT used_by_user_id FROM registration_invites WHERE code_hash=?",
                                (code_hash,)).fetchone()
            if not invite or invite["used_by_user_id"] is not None:
                raise HTTPException(400, "Invalid or used invite code")
            try:
                user_id = next_account_id(db)
                db.execute(
                    "INSERT INTO users(id,username,password_hash,role) VALUES(?,?,?,'member')",
                    (user_id, registration.username, passwords.hash(registration.password)),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Username already taken") from None
            db.execute("UPDATE registration_invites SET used_by_user_id=? WHERE code_hash=?",
                       (user_id, code_hash))
            row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return token_for(row)

    from . import coach, media, nutrition, plans, privacy, readiness, restore, training, voice, wearables
    privacy.mount(app, current_user, passwords)
    training.mount(app, current_user)
    nutrition.mount(app, current_user)
    readiness.mount(app, current_user)
    restore.mount(app, current_user)
    coach.mount(app, current_user)
    plans.mount(app, current_user)
    voice.mount(app, current_user)
    media.mount(app, current_user)
    wearables.mount(app, current_user)
    return app


app = create_app()
