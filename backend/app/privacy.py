"""Account-scoped purpose choices and deletion for the local development server."""
import os
import shutil
from pathlib import Path

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool

from .database import connect, database_path

PURPOSES = (
    "allergens", "nutrition", "readiness", "wearables", "squads", "squad_fueling",
    "coach", "ai_memory", "photos", "voice", "visuals",
)


class Choice(BaseModel):
    enabled: StrictBool
    revision: int = Field(ge=0, strict=True)


class DeleteAccount(BaseModel):
    password: str = Field(min_length=1, max_length=256)


def choice(db, user_id, purpose):
    row = db.execute(
        "SELECT enabled,revision FROM privacy_choices WHERE user_id=? AND purpose=?",
        (user_id, purpose),
    ).fetchone()
    return {"enabled": bool(row["enabled"]), "revision": row["revision"]} if row else {
        "enabled": False, "revision": 0,
    }


def require(db, user_id, purpose, revision=None):
    status = choice(db, user_id, purpose)
    if not status["enabled"] or (revision is not None and revision != status["revision"]):
        raise HTTPException(403, f"Enable {purpose.replace('_', ' ')} in the Privacy Center first.")
    return status["revision"]


def optional_access(current_user, purpose):
    def access(user=Depends(current_user)):
        with connect() as db:
            revision = require(db, user["id"], purpose)
        return {**user, "privacy_revision": revision}
    return access


def remember(db, user_id, kind, record_id, text):
    if choice(db, user_id, "ai_memory")["enabled"]:
        db.execute(
            "INSERT OR IGNORE INTO memory_entries(user_id,source_type,source_id,text) VALUES(?,?,?,?)",
            (user_id, kind, record_id, text),
        )


def chroma_client():
    import chromadb

    return chromadb.PersistentClient(
        path=os.environ.get("ATHLETE_CHROMA_PATH", "data/chroma"),
        settings=chromadb.Settings(anonymized_telemetry=False),
    )


def remove_vectors(user_id):
    path = Path(os.environ.get("ATHLETE_CHROMA_PATH", "data/chroma"))
    if not path.exists():
        return
    try:
        client = chroma_client()
        name = f"user_memory_{user_id}"
        if any(getattr(item, "name", item) == name for item in client.list_collections(limit=None)):
            client.delete_collection(name)
    except Exception as error:
        raise HTTPException(503, "Vector storage could not be cleared. Check local Chroma access and retry.") from error


def purge_vectors(db, user_id):
    """Keep the vector store out of retrieval while a failed purge is retried."""
    try:
        remove_vectors(user_id)
    except HTTPException:
        db.execute("INSERT OR IGNORE INTO pending_vector_cleanup VALUES(?)", (user_id,))
        return False
    db.execute("DELETE FROM pending_vector_cleanup WHERE user_id=?", (user_id,))
    return True


def delete_files(user_id):
    for store in ("photos", "generated_images"):
        path = database_path().parent / store / str(user_id)
        if path.exists():
            shutil.rmtree(path)


def delete_rows(db, user_id):
    args = (user_id,)
    db.execute("DELETE FROM registration_invites WHERE created_by_user_id=? OR used_by_user_id=?", args * 2)
    db.execute("DELETE FROM squad_events WHERE created_by_user_id=?", args)
    db.execute("DELETE FROM squad_members WHERE user_id=?", args)
    for row in db.execute("SELECT id FROM squads WHERE created_by_user_id=?", args).fetchall():
        squad = (row["id"],)
        successor = db.execute(
            "SELECT min(user_id) FROM squad_members WHERE squad_id=?", squad,
        ).fetchone()[0]
        if successor is not None:
            db.execute("UPDATE squads SET created_by_user_id=?,invite_expires_at=NULL WHERE id=?", (successor, *squad))
            db.execute("UPDATE squad_members SET role='owner' WHERE squad_id=? AND user_id=?", (*squad, successor))
        else:
            db.execute("UPDATE workout_sessions SET squad_id=NULL WHERE squad_id=?", squad)
            db.execute("UPDATE event_fueling_plans SET squad_id=NULL WHERE squad_id=?", squad)
            db.execute("DELETE FROM squad_events WHERE squad_id=?", squad)
            db.execute("DELETE FROM squads WHERE id=?", squad)
    db.execute("DELETE FROM workout_sets WHERE session_id IN (SELECT id FROM workout_sessions WHERE user_id=?)", args)
    for table in (
        "event_fueling_plans", "workout_sessions", "exercises", "food_logs", "meal_presets",
        "readiness_logs", "photo_food_scans", "wearable_connections", "coaching_messages",
        "memory_entries", "ai_usage", "subscriptions", "privacy_choices", "pending_vector_cleanup",
    ):
        db.execute(f"DELETE FROM {table} WHERE user_id=?", args)
    db.execute("DELETE FROM users WHERE id=?", args)


def mount(app, current_user, passwords):
    @app.get("/api/privacy")
    def choices(user=Depends(current_user)):
        with connect() as db:
            return {purpose: choice(db, user["id"], purpose) for purpose in PURPOSES}

    @app.put("/api/privacy/{purpose}")
    def change_choice(purpose: str, item: Choice, user=Depends(current_user)):
        if purpose not in PURPOSES:
            raise HTTPException(404, "Privacy choice unavailable")
        user_id = user["id"]
        cleanup_pending = False
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = choice(db, user_id, purpose)
            if item.revision != previous["revision"]:
                raise HTTPException(409, "This choice changed. Review the current setting and try again.")
            if not item.enabled and purpose in ("ai_memory", "nutrition", "readiness"):
                # Vectors contain a mixture of sources. Rebuild from the records that remain.
                cleanup_pending = not purge_vectors(db, user_id)
                if purpose == "ai_memory":
                    db.execute("DELETE FROM memory_entries WHERE user_id=?", (user_id,))
                    db.execute("DELETE FROM coaching_messages WHERE user_id=?", (user_id,))
                else:
                    db.execute("DELETE FROM memory_entries WHERE user_id=? AND source_type=?",
                               (user_id, "food" if purpose == "nutrition" else "readiness"))
            if not item.enabled and purpose == "allergens":
                db.execute("UPDATE users SET blocked_allergens_json='[]' WHERE id=?", (user_id,))
            if not item.enabled and purpose == "squads":
                db.execute("UPDATE squads SET invite_expires_at=NULL WHERE created_by_user_id=?", (user_id,))
                db.execute("UPDATE squad_members SET share_workouts_bool=0,share_streaks_bool=0 WHERE user_id=?",
                           (user_id,))
            if not item.enabled and purpose in ("squad_fueling", "squads"):
                db.execute("UPDATE event_fueling_plans SET squad_id=NULL WHERE user_id=?", (user_id,))
            revision = item.revision + 1
            db.execute(
                """INSERT INTO privacy_choices(user_id,purpose,enabled,revision) VALUES(?,?,?,?)
                   ON CONFLICT(user_id,purpose) DO UPDATE
                   SET enabled=excluded.enabled,revision=excluded.revision,changed_at=CURRENT_TIMESTAMP""",
                (user_id, purpose, item.enabled, revision),
            )
        result = {"enabled": item.enabled, "revision": revision}
        if cleanup_pending:
            result["cleanup_pending"] = True
        return result

    @app.delete("/api/privacy/account")
    def delete_account(item: DeleteAccount, user=Depends(current_user)):
        user_id = user["id"]
        with connect() as db:
            row = db.execute("SELECT password_hash FROM users WHERE id=?", (user_id,)).fetchone()
            if not row or not passwords.verify(item.password, row["password_hash"]):
                raise HTTPException(403, "Enter your current password to confirm account deletion.")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM subscriptions WHERE user_id=? AND subscription_id IS NOT NULL AND "
                "status NOT IN ('canceled','incomplete_expired')", (user_id,),
            ).fetchone():
                raise HTTPException(409, "Resolve the subscription with the server operator before deleting this account.")
            remove_vectors(user_id)
            try:
                delete_files(user_id)
            except OSError as error:
                raise HTTPException(503, "Media storage could not be cleared. Retry account deletion.") from error
            delete_rows(db, user_id)
        return {"deleted": True}
