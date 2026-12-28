import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from .database import connect
from .privacy import optional_access, require
from .service_http import direct_http


class GarminPreview(BaseModel):
    api_key: str = Field(min_length=10, max_length=1000)
    date: date


class ActivitySummary(BaseModel):
    date: date
    file_type: Literal["FIT", "TCX", "GPX"]
    kind: Literal["Run", "Ride", "Walk", "Hike", "Swim", "Workout"]
    duration_seconds: int | None = Field(default=None, ge=0, le=604800)
    distance_meters: int | None = Field(default=None, ge=0, le=10_000_000)
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


def garmin_preview(api_key, day):
    base = "https://personal.connectapi.garmin.com"
    token_request = urllib.request.Request(
        base + "/personalapitoken-service/personal-api/personal-api-key/token",
        data=b"", headers={"Authorization": f"ApiKey {api_key}"}, method="POST",
    )
    try:
        with direct_http.open(token_request, timeout=12) as response:
            token_data = response.read(10000).decode().strip()
        try:
            token = json.loads(token_data)
            if isinstance(token, dict):
                token = token.get("access_token", "")
        except ValueError:
            token = token_data
        if not token or not isinstance(token, str):
            raise ValueError("Token exchange returned no access token")
        dates = urllib.parse.urlencode({"startDate": day, "endDate": day})
        paths = {
            "daily_summary": "/usersummary-service/v2/dailysummaries?" + dates,
            "body_battery": "/wellness-service/wellness/bodyBattery/reports/daily?" + dates,
            "sleep": "/sleep-service/sleep/dailySleep?date=" + urllib.parse.quote(day),
            "heart_rate": "/wellness-service/wellness/dailyHeartRate?date=" + urllib.parse.quote(day),
        }
        result = {}
        for name, path in paths.items():
            request = urllib.request.Request(base + path, headers={"Authorization": f"Bearer {token}"})
            with direct_http.open(request, timeout=12) as response:
                result[name] = json.loads(response.read(2_000_000))
        return result
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(502, "Garmin Personal API request failed; check the key and date") from error



def mount(app, current_user):
    wearables_access = optional_access(current_user, "wearables")


    @app.post("/api/wearables/activity", status_code=201)
    def save_activity(item: ActivitySummary, user=Depends(wearables_access)):
        entry_id = "wearable-" + item.fingerprint
        details = [f"{item.file_type} import"]
        if item.duration_seconds is not None:
            minutes, seconds = divmod(item.duration_seconds, 60)
            details.append(f"{minutes} min {seconds:02} sec")
        if item.distance_meters is not None:
            details.append(f"{item.distance_meters / 1000:.2f} km")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "wearables", user["privacy_revision"])
            existing = db.execute(
                "SELECT id FROM workout_sessions WHERE user_id=? AND client_entry_id=?",
                (user["id"], entry_id),
            ).fetchone()
            if existing:
                return {"id": existing["id"], "duplicate": True}
            saved = db.execute(
                """INSERT INTO workout_sessions
                   (user_id,date,mode,split_type,notes,completed_at,client_entry_id)
                   SELECT id,?,active_mode,?,?,?,? FROM users WHERE id=?""",
                (item.date.isoformat(), item.kind, " · ".join(details),
                 datetime.now(UTC).isoformat(), entry_id, user["id"]),
            )
        return {"id": saved.lastrowid, "duplicate": False}

    @app.post("/api/wearables/garmin/preview")
    def preview(item: GarminPreview, user=Depends(wearables_access)):
        # No API key or bearer token is saved. User must explicitly provide the key for each preview.
        return {"date": item.date.isoformat(), "provider": "garmin_personal",
                "data": garmin_preview(item.api_key, item.date.isoformat()),
                "saved_to_readiness": False}
