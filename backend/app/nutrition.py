import json
from datetime import date

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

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


class FuelingRequest(BaseModel):
    event_date: date
    event_type: str = Field(min_length=2, max_length=80)
    duration_mins: int = Field(ge=10, le=1440)
    is_ruck: bool = False
    squad_id: int | None = None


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

    @app.post("/api/nutrition/food", status_code=201)
    def add_food(item: FoodEntry, user=Depends(current_user)):
        flags = allergen_flags(item.ingredients, blocked(user["id"]))
        if flags:
            raise HTTPException(422, {"blocked_allergens": flags})
        if not item.label_checked:
            raise HTTPException(422, "Confirm the complete ingredient label and cross-contact risk before saving")
        with connect() as db:
            food_id = db.execute(
                """INSERT INTO food_logs(user_id,date,meal_name,calories,fluid_ml,protein_g,carbs_g,fat_g)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (user["id"], item.date.isoformat(), item.meal_name, item.calories,
                 item.fluid_ml, item.protein_g, item.carbs_g, item.fat_g),
            ).lastrowid
            db.execute("INSERT OR IGNORE INTO memory_entries(user_id,source_type,source_id,text) VALUES(?,?,?,?)",
                       (user["id"], "food", food_id, f"Meal {item.date}: {item.meal_name}, {item.calories} kcal"))
        return {"id": food_id}

    @app.get("/api/nutrition/food")
    def food(user=Depends(current_user)):
        with connect() as db:
            rows = db.execute("SELECT * FROM food_logs WHERE user_id=? ORDER BY date DESC,id DESC LIMIT 100",
                              (user["id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/nutrition/fueling", status_code=201)
    def create_plan(item: FuelingRequest, user=Depends(current_user)):
        timeline = fueling_timeline(item.duration_mins, item.is_ruck)
        with connect() as db:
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

    @app.get("/api/nutrition/week")
    def week(user=Depends(current_user)):
        with connect() as db:
            target = db.execute("SELECT daily_calorie_target FROM users WHERE id=?", (user["id"],)).fetchone()[0]
            rows = db.execute(
                """SELECT date, mode FROM workout_sessions WHERE user_id=? AND date BETWEEN date('now') AND date('now','+6 days')""",
                (user["id"],),
            ).fetchall()
        heavy_dates = {row["date"] for row in rows if row["mode"] != "travel"}
        return {"heavy_days": sorted(heavy_dates), "base_target": target,
                "guidance": "Do not create a deficit on heavy training days; adjust intake to exertion.",
                "targets_generated": False}
