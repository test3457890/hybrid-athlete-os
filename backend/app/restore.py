"""Restore private records from this app's JSON export into an otherwise empty account.

Shared squad state, images, passwords, and allergen settings are deliberately excluded.
"""

import json
import sqlite3
from datetime import date

from fastapi import Depends, HTTPException, Request

from .database import connect
from .privacy import remember, require
from .nutrition import allergen_flags

MAX_BACKUP_BYTES = 5_000_000
MAX_ROWS = 10000
TABLES = ("exercises", "workout_sessions", "workout_sets", "meal_presets",
          "food_logs", "readiness_logs", "event_fueling_plans", "coaching_messages")


def rows(data, table):
    items = data.get(table, [])
    if not isinstance(items, list) or len(items) > MAX_ROWS or any(not isinstance(item, dict) for item in items):
        raise HTTPException(422, f"Invalid {table} rows")
    return items


def insert(db, table, fields, values):
    names = ",".join(fields)
    marks = ",".join("?" for _ in fields)
    return db.execute(f"INSERT INTO {table}({names}) VALUES({marks})", values).lastrowid


def check_date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise HTTPException(422, "Backup contains an invalid date") from None


def mount(app, current_user):
    @app.post("/api/import/personal-backup")
    async def restore_backup(request: Request, user=Depends(current_user)):
        # Stream with a hard cap even when Content-Length is absent.
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_BACKUP_BYTES:
                raise HTTPException(413, "Backup exceeds 5 MB")
        try:
            backup = json.loads(body)
            if backup.get("format") != "hybrid-athlete-os-v1" or not isinstance(backup.get("data"), dict):
                raise ValueError("Unexpected backup format")
            data = backup["data"]
            source = {table: rows(data, table) for table in TABLES}
            photos = rows(data, "photo_food_scans")
        except (ValueError, TypeError, AttributeError, UnicodeError) as error:
            raise HTTPException(422, f"Invalid backup: {error}") from None

        def key(row):
            value = row.get("id")
            if not isinstance(value, int) or value < 1:
                raise HTTPException(422, "Backup row has an invalid ID")
            return value

        try:
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                for purpose, tables in (
                    ("nutrition", ("food_logs", "meal_presets", "event_fueling_plans")),
                    ("readiness", ("readiness_logs",)),
                    ("ai_memory", ("coaching_messages",)),
                ):
                    if any(source[table] for table in tables):
                        require(db, user["id"], purpose)
                for table in ("workout_sessions", "food_logs", "readiness_logs", "event_fueling_plans",
                              "photo_food_scans", "coaching_messages"):
                    if db.execute(f"SELECT 1 FROM {table} WHERE user_id=? LIMIT 1", (user["id"],)).fetchone():
                        raise HTTPException(409, "Restore requires an account with no personal logs")

                blocked = json.loads(db.execute("SELECT blocked_allergens_json FROM users WHERE id=?",
                                                (user["id"],)).fetchone()[0])
                for row in source["food_logs"]:
                    if not isinstance(row.get("ingredients_text"), str) or not row["ingredients_text"].strip() or row.get("label_checked") not in (1, True):
                        raise HTTPException(422, "Food logs require confirmed ingredient labels")
                    if allergen_flags(row["ingredients_text"], blocked):
                        raise HTTPException(422, "Backup food conflicts with the current allergen shield")
                for row in source["meal_presets"]:
                    if not isinstance(row.get("ingredients_text"), str) or not row["ingredients_text"].strip():
                        raise HTTPException(422, "Meal preset has no ingredients")

                exercise_ids = {}
                for row in source["exercises"]:
                    old = key(row)
                    if old in exercise_ids or not row.get("name") or row.get("category") not in ("upper", "lower", "core", "cardio"):
                        raise HTTPException(422, "Invalid or duplicate exercise")
                    existing = db.execute("SELECT id FROM exercises WHERE user_id=? AND name=?",
                                          (user["id"], row["name"])).fetchone()
                    exercise_ids[old] = existing["id"] if existing else insert(
                        db, "exercises", ("user_id", "name", "category", "equipment_notes", "default_sets", "default_reps", "video_url"),
                        (user["id"], row["name"], row["category"], row.get("equipment_notes"),
                         row.get("default_sets"), row.get("default_reps"), row.get("video_url")))

                preset_ids = {}
                for row in source["meal_presets"]:
                    old = key(row)
                    if old in preset_ids or not row.get("name"):
                        raise HTTPException(422, "Invalid or duplicate meal preset")
                    existing = db.execute("SELECT id FROM meal_presets WHERE user_id=? AND name=?",
                                          (user["id"], row["name"])).fetchone()
                    preset_ids[old] = existing["id"] if existing else insert(
                        db, "meal_presets", ("user_id", "name", "calories", "protein_g", "carbs_g", "fat_g", "cost_tier", "ingredients_text", "is_allergen_safe"),
                        (user["id"], row["name"], row.get("calories"), row.get("protein_g"), row.get("carbs_g"),
                         row.get("fat_g"), row.get("cost_tier"), row["ingredients_text"], 0))

                session_ids = {}
                for row in source["workout_sessions"]:
                    old = key(row)
                    if old in session_ids:
                        raise HTTPException(422, "Duplicate workout session")
                    session_ids[old] = insert(db, "workout_sessions",
                        ("user_id", "date", "mode", "split_type", "notes", "volume_warning_triggered", "completed_at", "client_entry_id"),
                        (user["id"], check_date(row.get("date")), row.get("mode") or "full_week", row.get("split_type"),
                         row.get("notes"), row.get("volume_warning_triggered") or 0, row.get("completed_at"), row.get("client_entry_id")))
                for row in source["workout_sets"]:
                    if row.get("session_id") not in session_ids or row.get("exercise_id") not in exercise_ids:
                        raise HTTPException(422, "Workout set references an unknown session or exercise")
                    insert(db, "workout_sets", ("session_id", "exercise_id", "set_number", "weight", "reps", "rpe"),
                           (session_ids[row["session_id"]], exercise_ids[row["exercise_id"]], row.get("set_number"),
                            row.get("weight"), row.get("reps"), row.get("rpe")))
                for row in source["food_logs"]:
                    insert(db, "food_logs", ("user_id", "date", "meal_name", "calories", "fluid_ml", "protein_g", "carbs_g", "fat_g", "ingredients_text", "label_checked", "client_entry_id"),
                           (user["id"], check_date(row.get("date")), row.get("meal_name"), row.get("calories"),
                            row.get("fluid_ml"), row.get("protein_g"), row.get("carbs_g"), row.get("fat_g"),
                            row["ingredients_text"], 1, row.get("client_entry_id")))
                for row in source["readiness_logs"]:
                    insert(db, "readiness_logs", ("user_id", "date", "source_provider", "device_model", "rhr_7d", "body_battery", "sleep_score", "active_calories", "energy_1_to_10", "activity_tags_json", "alert_status", "client_entry_id"),
                           (user["id"], check_date(row.get("date")), row.get("source_provider"), row.get("device_model"),
                            row.get("rhr_7d"), row.get("body_battery"), row.get("sleep_score"), row.get("active_calories"),
                            row.get("energy_1_to_10"), row.get("activity_tags_json"), row.get("alert_status"), row.get("client_entry_id")))
                for row in source["event_fueling_plans"]:
                    meal = row.get("recovery_meal_id")
                    if meal is not None and meal not in preset_ids:
                        raise HTTPException(422, "Event references an unknown recovery meal")
                    insert(db, "event_fueling_plans", ("user_id", "event_date", "event_type", "duration_mins", "is_ruck", "timeline_json", "garmin_alerts_text", "recovery_meal_id"),
                           (user["id"], check_date(row.get("event_date")), row.get("event_type"), row.get("duration_mins"),
                            row.get("is_ruck") or 0, row.get("timeline_json"), row.get("garmin_alerts_text"),
                            preset_ids.get(meal)))
                for row in source["coaching_messages"]:
                    if row.get("role") not in ("user", "assistant"):
                        raise HTTPException(422, "Invalid coaching message role")
                    insert(db, "coaching_messages", ("user_id", "role", "content", "created_at"),
                           (user["id"], row["role"], row.get("content") or "", row.get("created_at")))
                # Recreate search memories with new private IDs; vectors are rebuilt on the next coach query.
                for table, kind, label in (("workout_sessions", "workout", "Workout"),
                                           ("food_logs", "food", "Meal"), ("readiness_logs", "readiness", "Readiness")):
                    for item in db.execute(f"SELECT id,date FROM {table} WHERE user_id=?", (user["id"],)):
                        remember(db, user["id"], kind, item["id"], f"{label} {item['date']} restored from backup")
        except (sqlite3.Error, OverflowError, TypeError) as error:
            raise HTTPException(422, "Backup contains invalid or conflicting record values") from error
        return {"restored": {name: len(source[name]) for name in TABLES},
                "skipped_photo_scans": len(photos),
                "note": "Squads, images, account settings, and original vector embeddings are not restored."}
