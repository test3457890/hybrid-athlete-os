import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "athlete.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS account_sequence (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1), last_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS privacy_choices (
 user_id INTEGER NOT NULL REFERENCES users(id), purpose TEXT NOT NULL,
 enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), revision INTEGER NOT NULL,
 changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(user_id,purpose)
);
CREATE TABLE IF NOT EXISTS pending_vector_cleanup (
 user_id INTEGER PRIMARY KEY REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','member')),
 height_in REAL, weight_lbs REAL,
 blocked_allergens_json TEXT NOT NULL DEFAULT '[]',
 active_mode TEXT NOT NULL DEFAULT 'full_week',
 daily_calorie_target INTEGER, daily_protein_target INTEGER, rhr_baseline REAL
);
CREATE TRIGGER IF NOT EXISTS guard_admin_allergen_change
BEFORE UPDATE OF blocked_allergens_json ON users
WHEN OLD.role = 'admin' AND NEW.blocked_allergens_json NOT IN ('[]', OLD.blocked_allergens_json)
BEGIN SELECT RAISE(ABORT, 'Admin allergen shield is immutable'); END;
CREATE TABLE IF NOT EXISTS registration_invites (
 code_hash TEXT PRIMARY KEY, created_by_user_id INTEGER NOT NULL REFERENCES users(id),
 used_by_user_id INTEGER UNIQUE REFERENCES users(id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS squads (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, invite_code TEXT NOT NULL UNIQUE,
 created_by_user_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS squad_members (
 squad_id INTEGER NOT NULL REFERENCES squads(id), user_id INTEGER NOT NULL REFERENCES users(id),
 role TEXT NOT NULL DEFAULT 'member', share_workouts_bool INTEGER NOT NULL DEFAULT 0,
 share_streaks_bool INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (squad_id,user_id)
);
CREATE TABLE IF NOT EXISTS squad_events (
 id INTEGER PRIMARY KEY, squad_id INTEGER NOT NULL REFERENCES squads(id),
 created_by_user_id INTEGER NOT NULL REFERENCES users(id),
 title TEXT NOT NULL, event_date TEXT NOT NULL, event_type TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS exercises (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL,
 category TEXT NOT NULL, equipment_notes TEXT, default_sets INTEGER, default_reps INTEGER,
 generated_image_path TEXT, video_url TEXT, UNIQUE(user_id,name)
);
CREATE TABLE IF NOT EXISTS workout_sessions (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 squad_id INTEGER REFERENCES squads(id), date TEXT NOT NULL, mode TEXT NOT NULL,
 split_type TEXT, notes TEXT, volume_warning_triggered INTEGER NOT NULL DEFAULT 0,
 completed_at TEXT, client_entry_id TEXT
);
CREATE TABLE IF NOT EXISTS workout_sets (
 id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES workout_sessions(id),
 exercise_id INTEGER NOT NULL REFERENCES exercises(id), set_number INTEGER NOT NULL,
 weight REAL, reps INTEGER, rpe REAL
);
CREATE TABLE IF NOT EXISTS meal_presets (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL,
 calories INTEGER, protein_g REAL, carbs_g REAL, fat_g REAL, cost_tier TEXT,
 ingredients_text TEXT NOT NULL, is_allergen_safe INTEGER NOT NULL DEFAULT 0,
 generated_image_path TEXT, UNIQUE(user_id,name)
);
CREATE TABLE IF NOT EXISTS food_logs (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), date TEXT NOT NULL,
 meal_name TEXT NOT NULL, calories INTEGER, fluid_ml REAL,
 protein_g REAL, fat_g REAL, carbs_g REAL, ingredients_text TEXT, label_checked INTEGER NOT NULL DEFAULT 0,
 client_entry_id TEXT
);
CREATE TABLE IF NOT EXISTS readiness_logs (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), date TEXT NOT NULL,
 source_provider TEXT, device_model TEXT, rhr_7d REAL, body_battery INTEGER,
 sleep_score INTEGER, active_calories INTEGER, energy_1_to_10 INTEGER,
 activity_tags_json TEXT, alert_status TEXT, client_entry_id TEXT
);
CREATE TABLE IF NOT EXISTS event_fueling_plans (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 squad_id INTEGER REFERENCES squads(id), event_date TEXT NOT NULL, event_type TEXT NOT NULL,
 duration_mins INTEGER NOT NULL, is_ruck INTEGER NOT NULL DEFAULT 0, timeline_json TEXT,
 garmin_alerts_text TEXT, recovery_meal_id INTEGER REFERENCES meal_presets(id)
);
CREATE TABLE IF NOT EXISTS photo_food_scans (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), timestamp TEXT NOT NULL,
 image_path TEXT, detected_items_json TEXT, calories_min INTEGER, calories_max INTEGER,
 fluid_ml REAL, protein_g REAL, carbs_g REAL, fat_g REAL, allergen_flag INTEGER
);
CREATE TABLE IF NOT EXISTS wearable_connections (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 provider TEXT NOT NULL, status TEXT NOT NULL, last_synced_at TEXT,
 token_metadata_encrypted BLOB, UNIQUE(user_id,provider)
);
CREATE TABLE IF NOT EXISTS coaching_messages (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 role TEXT NOT NULL CHECK(role IN ('user','assistant')),
 content TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS memory_entries (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 source_type TEXT NOT NULL, source_id INTEGER NOT NULL, text TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(user_id,source_type,source_id)
);
CREATE TABLE IF NOT EXISTS subscriptions (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), provider TEXT NOT NULL DEFAULT 'stripe',
 customer_id TEXT UNIQUE, subscription_id TEXT UNIQUE, status TEXT NOT NULL DEFAULT 'pending',
 price_id TEXT, current_period_end INTEGER, last_event_created INTEGER NOT NULL DEFAULT 0,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ai_usage (
 user_id INTEGER NOT NULL REFERENCES users(id), week_start TEXT NOT NULL,
 requests INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id, week_start)
);
"""


def database_path():
    return Path(os.environ.get("ATHLETE_DB_PATH", DEFAULT_DB))


@contextmanager
def connect():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        pass
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA secure_delete=ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def next_account_id(db):
    return db.execute(
        "UPDATE account_sequence SET last_id=max(last_id,(SELECT coalesce(max(id),0) FROM users))+1 "
        "WHERE singleton=1 RETURNING last_id"
    ).fetchone()[0]


def initialize():
    with connect() as db:
        db.executescript(SCHEMA)
        db.execute("DROP TRIGGER IF EXISTS prevent_admin_allergen_change")
        db.execute("INSERT OR IGNORE INTO account_sequence VALUES(1,0)")
        db.execute("UPDATE account_sequence SET last_id=max(last_id,(SELECT coalesce(max(id),0) FROM users))")
        for table, column, definition in [
            ("squads", "invite_expires_at", "TEXT"),
            ("exercises", "video_url", "TEXT"),
            ("workout_sessions", "completed_at", "TEXT"),
            ("workout_sessions", "client_entry_id", "TEXT"),
            ("readiness_logs", "client_entry_id", "TEXT"),
            ("food_logs", "ingredients_text", "TEXT"),
            ("food_logs", "label_checked", "INTEGER NOT NULL DEFAULT 0"),
            ("food_logs", "client_entry_id", "TEXT"),
        ]:
            existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        db.execute("UPDATE squads SET invite_code='legacy:' || id "
                   "WHERE invite_expires_at IS NULL AND invite_code NOT LIKE 'legacy:%' "
                   "AND invite_code NOT LIKE 'sha256:%'")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS readiness_client_id ON readiness_logs(user_id,client_entry_id)")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS workout_client_id ON workout_sessions(user_id,client_entry_id)")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS food_client_id ON food_logs(user_id,client_entry_id)")
