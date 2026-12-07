"""Expire local records and operator-managed snapshots in the dedicated backup folder."""
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .database import connect, database_path
from .privacy import purge_vectors

BACKUP_NAME = re.compile(r"athlete-snapshot-[0-9]{8}T[0-9]{6}Z\.zip")


def expire(now=None):
    now = now or datetime.now(UTC)
    root = database_path().parent
    days_30 = now - timedelta(days=30)
    days_90 = now - timedelta(days=90)
    year = now - timedelta(days=365)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for row in db.execute(
            """SELECT DISTINCT user_id FROM memory_entries WHERE datetime(created_at)<datetime(?)
               UNION SELECT DISTINCT user_id FROM coaching_messages WHERE datetime(created_at)<datetime(?)
               UNION SELECT user_id FROM pending_vector_cleanup""",
            (days_90.isoformat(), days_90.isoformat()),
        ).fetchall():
            purge_vectors(db, row["user_id"])
        for table in ("memory_entries", "coaching_messages"):
            db.execute(f"DELETE FROM {table} WHERE datetime(created_at)<datetime(?)", (days_90.isoformat(),))
        for table, column in (("food_logs", "date"), ("readiness_logs", "date"),
                              ("event_fueling_plans", "event_date"), ("squad_events", "event_date")):
            db.execute(f"DELETE FROM {table} WHERE {column}<?", (year.date().isoformat(),))
        db.execute("DELETE FROM workout_sets WHERE session_id IN (SELECT id FROM workout_sessions WHERE date<?)",
                   (year.date().isoformat(),))
        db.execute("DELETE FROM workout_sessions WHERE date<?", (year.date().isoformat(),))
        db.execute("DELETE FROM registration_invites WHERE datetime(created_at)<datetime(?)", (days_30.isoformat(),))
        db.execute("DELETE FROM ai_usage WHERE week_start<?", (days_30.date().isoformat(),))
        expired_photos = db.execute(
            "SELECT id,user_id FROM photo_food_scans WHERE datetime(timestamp)<datetime(?)",
            (days_30.isoformat(),),
        ).fetchall()
        for photo in expired_photos:
            folder = root / "photos" / str(photo["user_id"])
            for suffix in (".jpg", ".png"):
                (folder / f"{photo['id']}{suffix}").unlink(missing_ok=True)
        db.execute("DELETE FROM photo_food_scans WHERE datetime(timestamp)<datetime(?)", (days_30.isoformat(),))
        for path in (root / "generated_images").glob("*/*.png"):
            if path.parent.name.isdigit() and not path.is_symlink() and path.stat().st_mtime < days_30.timestamp():
                path.unlink(missing_ok=True)

    if folder := os.environ.get("ATHLETE_MANAGED_BACKUP_PATH"):
        for path in Path(folder).iterdir():
            if (BACKUP_NAME.fullmatch(path.name) and path.is_file() and not path.is_symlink()
                    and path.stat().st_mtime <= days_30.timestamp()):
                path.unlink(missing_ok=True)


if __name__ == "__main__":
    from .database import initialize

    initialize()
    expire()
