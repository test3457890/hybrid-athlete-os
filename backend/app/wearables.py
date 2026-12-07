import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from .privacy import optional_access


from .service_http import direct_http


class GarminPreview(BaseModel):
    api_key: str = Field(min_length=10, max_length=1000)
    date: date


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


    @app.post("/api/wearables/garmin/preview")
    def preview(item: GarminPreview, user=Depends(wearables_access)):
        # No API key or bearer token is saved. User must explicitly provide the key for each preview.
        return {"date": item.date.isoformat(), "provider": "garmin_personal",
                "data": garmin_preview(item.api_key, item.date.isoformat()),
                "saved_to_readiness": False}
