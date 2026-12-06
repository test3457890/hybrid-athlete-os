import secrets
from collections import defaultdict
from datetime import date, datetime, UTC

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from .database import connect

MODES = {"full_week", "crowded_gym", "travel", "run_circuit"}
VIDEOS = {
    "Squat": ("Learning to Squat", "Starting Strength", "https://www.youtube.com/watch?v=nhoikoUEI8U"),
    "Deadlift": ("Learning to Deadlift", "Starting Strength", "https://www.youtube.com/watch?v=p2OPUi4xGrM"),
    "Bench Press": ("Learning to Bench Press", "Starting Strength", "https://www.youtube.com/watch?v=rxD321l2svE"),
    "Chest/Bench Press": ("Learning to Bench Press", "Starting Strength", "https://www.youtube.com/watch?v=rxD321l2svE"),
    "Row": ("Seated Machine Row: Close Grip", "NASM", "https://www.youtube.com/watch?v=k0cTJCfxa0Y"),
    "Push-Up": ("How to do a Push-Up", "NASM", "https://www.youtube.com/watch?v=WDIpL0pjun0"),
}


class ModeChange(BaseModel):
    mode: str


class ExerciseCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    category: str = Field(pattern=r"^(upper|lower|core|cardio)$")
    equipment_notes: str = Field(default="", max_length=1000)


class SessionCreate(BaseModel):
    date: date
    split_type: str = Field(max_length=50)
    notes: str = Field(default="", max_length=2000)
    squad_id: int | None = None


class SetCreate(BaseModel):
    exercise_id: int
    weight: float = Field(ge=0, le=2000)
    reps: int = Field(ge=0, le=1000)
    rpe: float | None = Field(default=None, ge=0, le=10)


class SquadCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class SquadJoin(BaseModel):
    invite_code: str


class ShareSettings(BaseModel):
    share_workouts: bool = False
    share_streaks: bool = False


def session_owned(db, session_id, user_id):
    session = db.execute("SELECT * FROM workout_sessions WHERE id=? AND user_id=?",
                         (session_id, user_id)).fetchone()
    if not session:
        raise HTTPException(404, "Workout not found")
    return session


def diff_sessions(db, session):
    previous = db.execute(
        """SELECT id FROM workout_sessions WHERE user_id=? AND mode=? AND split_type=?
           AND completed_at IS NOT NULL AND id<>? AND (date<? OR (date=? AND id<?))
           ORDER BY date DESC,id DESC LIMIT 1""",
        (session["user_id"], session["mode"], session["split_type"], session["id"],
         session["date"], session["date"], session["id"]),
    ).fetchone()

    def totals(session_id):
        rows = db.execute(
            """SELECT e.name, SUM(s.weight*s.reps) AS volume, SUM(s.reps) AS reps,
               MAX(s.weight) AS max_weight FROM workout_sets s JOIN exercises e ON e.id=s.exercise_id
               WHERE s.session_id=? GROUP BY e.name""", (session_id,)
        ).fetchall()
        return {row["name"]: dict(row) for row in rows}

    current = totals(session["id"])
    old = totals(previous["id"]) if previous else {}
    return [{"exercise": name,
             "volume_delta": round((record["volume"] or 0) - (old.get(name, {}).get("volume") or 0), 2),
             "rep_delta": (record["reps"] or 0) - (old.get(name, {}).get("reps") or 0),
             "max_weight_delta": (record["max_weight"] or 0) - (old.get(name, {}).get("max_weight") or 0),
             "previous": name in old}
            for name, record in current.items()]


def mount(app, current_user):
    @app.get("/api/training/videos")
    def videos(user=Depends(current_user)):
        return [{"exercise": name, "title": title, "creator": creator, "url": url}
                for name, (title, creator, url) in VIDEOS.items()]

    @app.get("/api/exercises")
    def exercises(user=Depends(current_user)):
        with connect() as db:
            rows = db.execute("SELECT * FROM exercises WHERE user_id=? ORDER BY category,name",
                              (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/exercises", status_code=201)
    def create_exercise(item: ExerciseCreate, user=Depends(current_user)):
        with connect() as db:
            try:
                exercise_id = db.execute(
                    "INSERT INTO exercises(user_id,name,category,equipment_notes) VALUES(?,?,?,?)",
                    (user["id"], item.name, item.category, item.equipment_notes),
                ).lastrowid
            except Exception as error:
                if "UNIQUE constraint" in str(error):
                    raise HTTPException(409, "Exercise already exists") from None
                raise
        return {"id": exercise_id}

    @app.put("/api/training/mode")
    def change_mode(item: ModeChange, user=Depends(current_user)):
        if item.mode not in MODES:
            raise HTTPException(422, "Unknown training mode")
        with connect() as db:
            db.execute("UPDATE users SET active_mode=? WHERE id=?", (item.mode, user["id"]))
        return {"active_mode": item.mode}

    @app.get("/api/workouts")
    def workouts(user=Depends(current_user)):
        with connect() as db:
            rows = db.execute("SELECT * FROM workout_sessions WHERE user_id=? ORDER BY date DESC,id DESC LIMIT 100",
                              (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/workouts", status_code=201)
    def create_workout(item: SessionCreate, user=Depends(current_user)):
        with connect() as db:
            if item.squad_id and not db.execute("SELECT 1 FROM squad_members WHERE squad_id=? AND user_id=?",
                                                (item.squad_id, user["id"])).fetchone():
                raise HTTPException(403, "Not a squad member")
            mode = db.execute("SELECT active_mode FROM users WHERE id=?", (user["id"],)).fetchone()[0]
            session_id = db.execute(
                "INSERT INTO workout_sessions(user_id,squad_id,date,mode,split_type,notes) VALUES(?,?,?,?,?,?)",
                (user["id"], item.squad_id, item.date.isoformat(), mode, item.split_type, item.notes),
            ).lastrowid
        return {"id": session_id, "mode": mode}

    @app.post("/api/workouts/{session_id}/sets", status_code=201)
    def add_set(session_id: int, item: SetCreate, user=Depends(current_user)):
        with connect() as db:
            session = session_owned(db, session_id, user["id"])
            if session["completed_at"]:
                raise HTTPException(409, "Completed workout cannot be changed")
            if not db.execute("SELECT 1 FROM exercises WHERE id=? AND user_id=?",
                              (item.exercise_id, user["id"])).fetchone():
                raise HTTPException(404, "Exercise not found")
            number = db.execute("SELECT COUNT(*) FROM workout_sets WHERE session_id=? AND exercise_id=?",
                                (session_id, item.exercise_id)).fetchone()[0] + 1
            set_id = db.execute(
                "INSERT INTO workout_sets(session_id,exercise_id,set_number,weight,reps,rpe) VALUES(?,?,?,?,?,?)",
                (session_id, item.exercise_id, number, item.weight, item.reps, item.rpe),
            ).lastrowid
        return {"id": set_id, "set_number": number}

    @app.post("/api/workouts/{session_id}/complete")
    def complete(session_id: int, user=Depends(current_user)):
        with connect() as db:
            session = session_owned(db, session_id, user["id"])
            if not session["completed_at"]:
                db.execute("UPDATE workout_sessions SET completed_at=? WHERE id=?",
                           (datetime.now(UTC).isoformat(), session_id))
            count = db.execute("SELECT COUNT(DISTINCT exercise_id) FROM workout_sets WHERE session_id=?",
                               (session_id,)).fetchone()[0]
            warning = count > 12
            db.execute("UPDATE workout_sessions SET volume_warning_triggered=? WHERE id=?",
                       (int(warning), session_id))
            db.execute("INSERT OR IGNORE INTO memory_entries(user_id,source_type,source_id,text) VALUES(?,?,?,?)",
                       (user["id"], "workout", session_id,
                        f"Workout {session['date']}, {session['split_type']}, {count} exercises"))
            return {"id": session_id, "exercise_count": count, "volume_warning": warning,
                    "deltas": diff_sessions(db, session)}

    @app.post("/api/squads", status_code=201)
    def create_squad(item: SquadCreate, user=Depends(current_user)):
        code = secrets.token_urlsafe(20)
        with connect() as db:
            squad_id = db.execute(
                "INSERT INTO squads(name,invite_code,created_by_user_id) VALUES(?,?,?)",
                (item.name, code, user["id"]),
            ).lastrowid
            db.execute("INSERT INTO squad_members(squad_id,user_id,role) VALUES(?,?,'owner')",
                       (squad_id, user["id"]))
        return {"id": squad_id, "invite_code": code}

    @app.post("/api/squads/join")
    def join_squad(item: SquadJoin, user=Depends(current_user)):
        with connect() as db:
            squad = db.execute("SELECT id FROM squads WHERE invite_code=?", (item.invite_code,)).fetchone()
            if not squad:
                raise HTTPException(404, "Invite not found")
            db.execute("INSERT OR IGNORE INTO squad_members(squad_id,user_id,role) VALUES(?,?,'member')",
                       (squad["id"], user["id"]))
        return {"id": squad["id"]}

    @app.get("/api/squads")
    def squads(user=Depends(current_user)):
        with connect() as db:
            rows = db.execute("""SELECT s.id,s.name,m.role,m.share_workouts_bool,m.share_streaks_bool
                FROM squads s JOIN squad_members m ON m.squad_id=s.id
                WHERE m.user_id=? ORDER BY s.name""", (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.put("/api/squads/{squad_id}/sharing")
    def sharing(squad_id: int, settings: ShareSettings, user=Depends(current_user)):
        with connect() as db:
            result = db.execute("UPDATE squad_members SET share_workouts_bool=?,share_streaks_bool=? WHERE squad_id=? AND user_id=?",
                                (int(settings.share_workouts), int(settings.share_streaks), squad_id, user["id"]))
            if not result.rowcount:
                raise HTTPException(404, "Squad not found")
        return settings

    @app.get("/api/squads/{squad_id}/feed")
    def feed(squad_id: int, user=Depends(current_user)):
        with connect() as db:
            if not db.execute("SELECT 1 FROM squad_members WHERE squad_id=? AND user_id=?",
                              (squad_id, user["id"])).fetchone():
                raise HTTPException(404, "Squad not found")
            rows = db.execute(
                """SELECT u.username,w.date,w.split_type FROM workout_sessions w
                   JOIN squad_members m ON m.squad_id=w.squad_id AND m.user_id=w.user_id
                   JOIN users u ON u.id=w.user_id
                   WHERE w.squad_id=? AND w.completed_at IS NOT NULL AND m.share_workouts_bool=1
                   ORDER BY w.date DESC,w.id DESC LIMIT 50""", (squad_id,)
            ).fetchall()
        return [dict(row) for row in rows]
