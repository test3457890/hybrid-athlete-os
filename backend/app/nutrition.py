import json
from datetime import date

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from .privacy import optional_access, remember, require

from .database import connect

ALIASES = {
    "dairy": ("milk", "cheese", "whey", "casein", "butter", "yogurt", "cream"),
    "peanuts": ("peanut",),
    "tree nuts": ("almond", "walnut", "pecan", "cashew", "pistachio", "hazelnut"),
    "soy": ("soy", "tofu", "edamame"),
    "shellfish": ("shrimp", "prawn", "crab", "lobster", "clam", "oyster", "scallop"),
}


def allergen_flags(ingredients, blocked):
    text = ingredients.casefold()
    flags = set()
    for allergen in blocked:
        terms = (allergen, *ALIASES.get(allergen, ()))
        checked = text
        if allergen == "dairy":
            # Plant milks are not dairy ingredients, though their full labels still need checking.
            checked = checked.replace("coconut milk", "").replace("oat milk", "")
        if any(word.casefold() in checked for word in terms):
            flags.add(allergen)
    return sorted(flags)


class FoodEntry(BaseModel):
    date: date
    meal_name: str = Field(min_length=1, max_length=150)
    ingredients: str = Field(min_length=2, max_length=2000)
    label_checked: bool = False
    calories: int = Field(ge=0, le=10000)
    fluid_ml: float = Field(default=0, ge=0, le=10000)
    protein_g: float = Field(default=0, ge=0, le=1000)
    carbs_g: float = Field(default=0, ge=0, le=1000)
    fat_g: float = Field(default=0, ge=0, le=1000)
    client_entry_id: str | None = Field(default=None, min_length=16, max_length=80,
                                        pattern=r"^[a-zA-Z0-9-]+$")


class FuelingRequest(BaseModel):
    event_date: date
    event_type: str = Field(min_length=2, max_length=80)
    duration_mins: int = Field(ge=10, le=1440)
    is_ruck: bool = False
    squad_id: int | None = None


class Targets(BaseModel):
    daily_calorie_target: int = Field(ge=1200, le=8000)
    daily_protein_target: int = Field(ge=0, le=500)


class ShoppingRequest(BaseModel):
    preset_ids: list[int] = Field(min_length=1, max_length=30)


def fueling_timeline(duration, is_ruck):
    # Planning ranges only; actual hydration varies with sweat loss, conditions, and tolerance.
    lower, upper = (600, 900) if is_ruck else (500, 750)
    if duration < 60:
        carbohydrate = "Water plan; optional pre-event carbohydrate if appropriate."
    elif duration <= 90:
        carbohydrate = "Individualize carbohydrate needs; do not assume a gel is required."
    else:
        carbohydrate = "Consider 30–60 g carbohydrate per hour if tolerated and label verified."
    return {
        "t_minus": "Check the forecast and verify ingredient labels before the event.",
        "start": "Start with a water plan suited to conditions and your needs.",
        "intra_event": carbohydrate + " Take any gel with plain water, following its label.",
        "recovery": "Plan a substantial recovery meal and replace fluids gradually.",
        "water_ml_per_hour_range": [lower, upper],
        "garmin_alerts_text": "Optional: drink reminder every 20 minutes; fuel reminder every 45 minutes on long events.",
        "note": "Planning estimate, not a required drinking rate. Avoid forcing fluids.",
    }



def mount(app, current_user):
    nutrition_access = optional_access(current_user, "nutrition")


    def blocked(user_id):
        with connect() as db:
            row = db.execute("SELECT blocked_allergens_json FROM users WHERE id=?", (user_id,)).fetchone()
        return json.loads(row[0])

    @app.get("/api/nutrition/presets")
    def presets(user=Depends(current_user)):
        with connect() as db:
            entries = db.execute("SELECT * FROM meal_presets WHERE user_id=? ORDER BY name",
                                 (user["id"],)).fetchall()
        return [dict(item) for item in entries]

    @app.put("/api/nutrition/targets")
    def targets(item: Targets, user=Depends(nutrition_access)):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "nutrition", user["privacy_revision"])
            db.execute("UPDATE users SET daily_calorie_target=?,daily_protein_target=? WHERE id=?",
                       (item.daily_calorie_target, item.daily_protein_target, user["id"]))
        return item

    @app.post("/api/nutrition/shopping-list")
    def shopping_list(item: ShoppingRequest, user=Depends(current_user)):
        with connect() as db:
            entries = [db.execute("SELECT id,name,ingredients_text FROM meal_presets WHERE id=? AND user_id=?",
                                  (preset_id, user["id"])).fetchone() for preset_id in item.preset_ids]
        if any(entry is None for entry in entries):
            raise HTTPException(404, "Preset not found")
        blocked_list = blocked(user["id"])
        return {"items": [{"name": entry["name"], "ingredients": entry["ingredients_text"],
                           "blocked_matches": allergen_flags(entry["ingredients_text"], blocked_list),
                           "label_check_required": True} for entry in entries]}

    @app.post("/api/nutrition/food", status_code=201)
    def add_food(item: FoodEntry, user=Depends(nutrition_access)):
        with connect() as db:
            if item.client_entry_id:
                existing = db.execute("SELECT id FROM food_logs WHERE user_id=? AND client_entry_id=?",
                                      (user["id"], item.client_entry_id)).fetchone()
                if existing:
                    return {"id": existing["id"], "duplicate": True}
        flags = allergen_flags(item.ingredients, blocked(user["id"]))
        if flags:
            raise HTTPException(422, {"blocked_allergens": flags})
        if not item.label_checked:
            raise HTTPException(422, "Confirm the complete ingredient label and cross-contact risk before saving")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "nutrition", user["privacy_revision"])
            if item.client_entry_id:
                existing = db.execute("SELECT id FROM food_logs WHERE user_id=? AND client_entry_id=?",
                                      (user["id"], item.client_entry_id)).fetchone()
                if existing:
                    return {"id": existing["id"], "duplicate": True}
            food_id = db.execute(
                """INSERT INTO food_logs(user_id,date,meal_name,calories,fluid_ml,protein_g,carbs_g,fat_g,ingredients_text,label_checked,client_entry_id)
                   VALUES(?,?,?,?,?,?,?,?,?,1,?)""",
                (user["id"], item.date.isoformat(), item.meal_name, item.calories,
                 item.fluid_ml, item.protein_g, item.carbs_g, item.fat_g, item.ingredients,item.client_entry_id),
            ).lastrowid
            remember(db, user["id"], "food", food_id, f"Meal {item.date}: {item.meal_name}, {item.calories} kcal")
        return {"id": food_id}

    @app.get("/api/nutrition/food")
    def food(user=Depends(current_user)):
        with connect() as db:
            rows = db.execute("SELECT * FROM food_logs WHERE user_id=? ORDER BY date DESC,id DESC LIMIT 100",
                              (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/nutrition/fueling", status_code=201)
    def create_plan(item: FuelingRequest, user=Depends(nutrition_access)):
        timeline = fueling_timeline(item.duration_mins, item.is_ruck)
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "nutrition", user["privacy_revision"])
            if item.squad_id:
                require(db, user["id"], "squads")
                require(db, user["id"], "squad_fueling")
            if item.squad_id and not db.execute(
                "SELECT 1 FROM squad_members WHERE squad_id=? AND user_id=?",
                (item.squad_id, user["id"]),
            ).fetchone():
                raise HTTPException(403, "Not a squad member")
            plan_id = db.execute(
                """INSERT INTO event_fueling_plans
                   (user_id,squad_id,event_date,event_type,duration_mins,is_ruck,timeline_json,garmin_alerts_text)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (user["id"], item.squad_id, item.event_date.isoformat(), item.event_type,
                 item.duration_mins, int(item.is_ruck), json.dumps(timeline),
                 timeline["garmin_alerts_text"]),
            ).lastrowid
        return {"id": plan_id, "timeline": timeline}

    @app.get("/api/nutrition/fueling")
    def plans(user=Depends(current_user)):
        with connect() as db:
            rows = db.execute("SELECT * FROM event_fueling_plans WHERE user_id=? ORDER BY event_date DESC LIMIT 100",
                              (user["id"],)).fetchall()
        return [{**dict(row), "timeline": json.loads(row["timeline_json"])} for row in rows]

    @app.get("/api/squads/{squad_id}/fueling")
    def group_plans(squad_id: int, user=Depends(optional_access(current_user, "squads"))):
        with connect() as db:
            if not db.execute("SELECT 1 FROM squad_members WHERE squad_id=? AND user_id=?",
                              (squad_id, user["id"])).fetchone():
                raise HTTPException(404, "Squad not found")
            rows = db.execute(
                """SELECT p.id,p.event_date,p.event_type,p.duration_mins,p.is_ruck,p.timeline_json,
                          u.username AS created_by
                   FROM event_fueling_plans p JOIN users u ON u.id=p.user_id
                   JOIN privacy_choices c ON c.user_id=p.user_id AND c.purpose='squad_fueling' AND c.enabled=1
                   JOIN privacy_choices scope ON scope.user_id=p.user_id AND scope.purpose='squads' AND scope.enabled=1
                   WHERE p.squad_id=? ORDER BY p.event_date DESC,p.id DESC""", (squad_id,),
            ).fetchall()
        return [{"id": row["id"], "event_date": row["event_date"], "event_type": row["event_type"],
                 "duration_mins": row["duration_mins"], "is_ruck": bool(row["is_ruck"]),
                 "created_by": row["created_by"], "timeline": json.loads(row["timeline_json"])}
                for row in rows]

    @app.get("/api/nutrition/week")
    def week(user=Depends(current_user)):
        with connect() as db:
            target = db.execute("SELECT daily_calorie_target FROM users WHERE id=?", (user["id"],)).fetchone()[0]
            rows = db.execute(
                """SELECT date, mode FROM workout_sessions WHERE user_id=? AND date BETWEEN date('now') AND date('now','+6 days')""",
                (user["id"],),
            ).fetchall()
            events = db.execute(
                """SELECT event_date FROM event_fueling_plans WHERE user_id=?
                   AND event_date BETWEEN date('now') AND date('now','+6 days')""",
                (user["id"],),
            ).fetchall()
        heavy_dates = {row["date"] for row in rows if row["mode"] != "travel"}
        heavy_dates.update(row["event_date"] for row in events)
        from datetime import timedelta
        today = date.today()
        day_plan = [{"date": (today + timedelta(days=i)).isoformat(),
                     "classification": "high_exertion" if (today + timedelta(days=i)).isoformat() in heavy_dates else "recovery",
                     "suggested_calories": None if target is None else
                     target + (400 if (today + timedelta(days=i)).isoformat() in heavy_dates else 0)}
                    for i in range(7)]
        return {"days": day_plan, "base_target": target,
                "guidance": "Planning example only: do not create a deficit on heavy training days.",
                "targets_generated": target is not None}
