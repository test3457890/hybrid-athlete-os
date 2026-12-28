import csv
import io
import json
import zipfile
from datetime import date

from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .request_body import bounded_body
from .database import connect, database_path
from .privacy import optional_access, remember, require


class CheckIn(BaseModel):
    date: date
    rhr_7d: float | None = Field(default=None, ge=30, le=220)
    body_battery: int | None = Field(default=None, ge=0, le=100)
    sleep_score: int | None = Field(default=None, ge=0, le=100)
    energy_1_to_10: int = Field(ge=1, le=10)
    activity_tags: list[str] = Field(default_factory=list, max_length=10)
    client_entry_id: str | None = Field(default=None, min_length=16, max_length=80,
                                        pattern=r"^[a-zA-Z0-9-]+$")


def recovery_alert(body_battery, rhr, baseline):
    reasons = []
    if body_battery is not None and body_battery < 40:
        reasons.append("low_body_battery")
    if rhr is not None and baseline is not None and rhr >= baseline + 5:
        reasons.append("elevated_resting_heart_rate")
    return reasons



def mount(app, current_user):
    readiness_access = optional_access(current_user, "readiness")


    @app.post("/api/readiness", status_code=201)
    def add_checkin(item: CheckIn, user=Depends(readiness_access)):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "readiness", user["privacy_revision"])
            if item.client_entry_id:
                existing = db.execute("SELECT id FROM readiness_logs WHERE user_id=? AND client_entry_id=?",
                                      (user["id"], item.client_entry_id)).fetchone()
                if existing:
                    return {"id": existing["id"], "duplicate": True, "alert_reasons": []}
            prior = db.execute("""SELECT rhr_7d FROM readiness_logs WHERE user_id=? AND date>=date(?,'-14 days')
                                   AND date<? AND rhr_7d IS NOT NULL ORDER BY date DESC LIMIT 14""",
                               (user["id"], item.date.isoformat(), item.date.isoformat())).fetchall()
            baseline = sum(row[0] for row in prior) / len(prior) if len(prior) >= 7 else None
            reasons = recovery_alert(item.body_battery, item.rhr_7d, baseline)
            checkin_id = db.execute("""INSERT INTO readiness_logs
                (user_id,date,source_provider,rhr_7d,body_battery,sleep_score,energy_1_to_10,activity_tags_json,alert_status,client_entry_id)
                VALUES(?,?,'manual',?,?,?,?,?,?,?)""",
                (user["id"], item.date.isoformat(), item.rhr_7d, item.body_battery,
                 item.sleep_score, item.energy_1_to_10, json.dumps(item.activity_tags),
                 "recovery" if reasons else "normal", item.client_entry_id)).lastrowid
            remember(db, user["id"], "readiness", checkin_id, f"Readiness {item.date}: energy {item.energy_1_to_10}")
        return {"id": checkin_id, "alert_reasons": reasons, "rhr_baseline_14d": baseline}

    @app.get("/api/readiness")
    def checkins(user=Depends(current_user)):
        with connect() as db:
            rows = db.execute("SELECT * FROM readiness_logs WHERE user_id=? ORDER BY date DESC,id DESC LIMIT 100",
                              (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/readiness/import-csv")
    async def import_csv(request: Request, user=Depends(readiness_access)):
        raw = await bounded_body(request, maximum=200_000, detail="CSV must be between 1 byte and 200 KB")
        try:
            text = raw.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            required = {"date", "energy_1_to_10"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValueError("CSV requires date and energy_1_to_10 columns")
            rows = list(reader)
            if len(rows) > 500:
                raise ValueError("CSV exceeds 500 rows")
            entries = [CheckIn(date=row["date"], energy_1_to_10=row["energy_1_to_10"],
                              rhr_7d=row.get("rhr_7d") or None,
                              body_battery=row.get("body_battery") or None,
                              sleep_score=row.get("sleep_score") or None) for row in rows]
        except (UnicodeError, ValueError, TypeError, KeyError):
            raise HTTPException(422, "Invalid readiness CSV. Check the headers and each field.") from None
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "readiness", user["privacy_revision"])
            for item in entries:
                db.execute("""INSERT INTO readiness_logs
                   (user_id,date,source_provider,rhr_7d,body_battery,sleep_score,energy_1_to_10,activity_tags_json)
                   VALUES(?,?,'csv',?,?,?,?,?)""",
                   (user["id"], item.date.isoformat(), item.rhr_7d, item.body_battery,
                    item.sleep_score, item.energy_1_to_10, "[]"))
        return {"imported": len(entries)}

    def _csv_safe(value):
        if value is None:
            return ""
        text = str(value)
        if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
            return "'" + text
        return text

    @app.get("/api/readiness/summary")
    def readiness_summary(response: Response, user=Depends(current_user)):
        response.headers["Cache-Control"] = "no-store"
        with connect() as db:
            rows = db.execute(
                """SELECT date, rhr_7d, body_battery, sleep_score, energy_1_to_10
                   FROM readiness_logs WHERE user_id=? ORDER BY date DESC, id DESC LIMIT 100""",
                (user["id"],),
            ).fetchall()
            # Match the existing 14-day baseline horizon; count distinct dates
            # rather than unrelated older observations or duplicate entries.
            anchor = rows[0]["date"] if rows else None
            baseline_days = db.execute(
                """SELECT COUNT(DISTINCT date) FROM readiness_logs
                   WHERE user_id=? AND date>=date(?,'-13 days') AND date<=?
                   AND rhr_7d IS NOT NULL""",
                (user["id"], anchor, anchor),
            ).fetchone()[0] if anchor else 0
        total = len(rows)
        missing = {
            "rhr_7d": sum(1 for r in rows if r["rhr_7d"] is None),
            "body_battery": sum(1 for r in rows if r["body_battery"] is None),
            "sleep_score": sum(1 for r in rows if r["sleep_score"] is None),
        }
        rhr_present = sum(1 for r in rows if r["rhr_7d"] is not None)
        explanations = []
        if total == 0:
            explanations.append("No readiness check-ins recorded yet. Summary values stay empty until you choose to log entries.")
        else:
            if baseline_days < 7:
                explanations.append(f"Only {baseline_days} of 7 required days include resting heart rate in the 14-day window ending {anchor}; a 14-day RHR baseline is not yet available.")
            for field, label in (("body_battery", "body battery"), ("sleep_score", "sleep score")):
                if missing[field] > 0:
                    explanations.append(f"{missing[field]} of {total} entries omit optional {label} data; missing fields are left blank, not estimated.")
            if not explanations:
                explanations.append("All listed optional readiness fields are present for the recent entries.")
        return {
            "entry_count": total,
            "missing_optional_fields": missing,
            "rhr_baseline_ready": baseline_days >= 7,
            "rhr_baseline_days_present": baseline_days,
            "rhr_baseline_window_end": anchor,
            "rhr_entries_present": rhr_present,
            "incomplete_data_explanations": explanations,
            "disclaimer": "Informational tracking summary only; not medical advice, diagnosis, or dietary prescription.",
        }

    @app.get("/api/readiness/export.csv")
    def readiness_csv(user=Depends(current_user)):
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(("date", "source_provider", "rhr_7d", "body_battery", "sleep_score", "energy_1_to_10", "activity_tags", "alert_status"))
        with connect() as db:
            rows = db.execute(
                """SELECT date, source_provider, rhr_7d, body_battery, sleep_score, energy_1_to_10, activity_tags_json, alert_status
                   FROM readiness_logs WHERE user_id=? ORDER BY date DESC, id DESC""",
                (user["id"],),
            ).fetchall()
            for row in rows:
                writer.writerow(tuple(_csv_safe(v) for v in row))
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="readiness-checkins.csv"', "Cache-Control": "no-store"},
        )

    @app.get("/api/export/backup")
    def backup(user=Depends(current_user)):
        # Keep ownership filters explicit; do not export tokens, password hashes or other users' records.
        with connect() as db:
            tables = ("users", "exercises", "workout_sessions", "meal_presets", "food_logs",
                      "readiness_logs", "event_fueling_plans", "photo_food_scans", "coaching_messages",
                      "memory_entries", "privacy_choices", "ai_usage")
            data = {}
            for table in tables:
                rows = db.execute(f"SELECT * FROM {table} WHERE {'id' if table == 'users' else 'user_id'}=?",
                                  (user["id"],)).fetchall()
                data[table] = [dict(row) for row in rows]
            for row in data["users"]:
                row.pop("password_hash", None)
            for row in data["photo_food_scans"]:
                row.pop("image_path", None)
            data["subscriptions"] = [dict(row) for row in db.execute(
                """SELECT provider,customer_id,subscription_id,status,price_id,current_period_end,updated_at
                   FROM subscriptions WHERE user_id=?""", (user["id"],)
            )]
            data["squad_members"] = [dict(row) for row in db.execute(
                """SELECT squad_id,role,share_workouts_bool,share_streaks_bool
                   FROM squad_members WHERE user_id=?""", (user["id"],)
            )]
            data["squad_events"] = [dict(row) for row in db.execute(
                """SELECT id,squad_id,title,event_date,event_type,created_at
                   FROM squad_events WHERE created_by_user_id=?""", (user["id"],)
            )]
            ids = [row["id"] for row in data["workout_sessions"]]
            data["workout_sets"] = []
            for session_id in ids:
                data["workout_sets"].extend(
                    dict(row) for row in db.execute("SELECT * FROM workout_sets WHERE session_id=?", (session_id,))
                )
        return {"format": "hybrid-athlete-os-v1", "data": data}

    @app.get("/api/export/workouts.csv")
    def workout_csv(user=Depends(current_user)):
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(("date", "split_type", "exercise", "set_number", "weight", "reps", "rpe"))
        with connect() as db:
            rows = db.execute(
                """SELECT w.date,w.split_type,e.name,s.set_number,s.weight,s.reps,s.rpe
                   FROM workout_sets s JOIN workout_sessions w ON w.id=s.session_id
                   JOIN exercises e ON e.id=s.exercise_id
                   WHERE w.user_id=? ORDER BY w.date,w.id,s.id""", (user["id"],)
            )
            for row in rows:
                writer.writerow(tuple(row))
        output.seek(0)
        return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": "attachment; filename=workouts.csv"})

    @app.get("/api/export/archive.zip")
    def archive(user=Depends(current_user)):
        output = io.BytesIO()
        backup_data = backup(user)
        root = database_path().parent
        folders = [root / "photos" / str(user["id"]), root / "generated_images" / str(user["id"])]
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive_file:
            archive_file.writestr("backup.json", json.dumps(backup_data, indent=2))
            total = 0
            for folder in folders:
                if not folder.exists():
                    continue
                for image in folder.glob("*"):
                    if not image.is_file() or image.suffix.lower() not in (".png", ".jpg", ".jpeg"):
                        continue
                    size = image.stat().st_size
                    total += size
                    if total > 50_000_000:
                        raise HTTPException(413, "Image archive exceeds 50 MB; back up large images separately")
                    archive_file.write(image, arcname=f"{folder.parent.name}/{image.name}")
        output.seek(0)
        return StreamingResponse(output, media_type="application/zip",
                                 headers={"Content-Disposition": "attachment; filename=athlete-archive.zip"})
