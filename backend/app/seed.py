import os
import sys
import json
from pathlib import Path

from pwdlib import PasswordHash

from .database import connect, initialize, next_account_id

EXERCISES = [
 ("Squat", "lower", "Choose a comfortable variation"),
 ("Hinge", "lower", "Choose a comfortable variation"),
 ("Press", "upper", "Choose a comfortable variation"),
 ("Row", "upper", "Choose a comfortable variation"),
 ("Plank", "core", "Choose a comfortable variation"),
 ("Push-Up", "upper", "Bodyweight; adjust difficulty to ability"),
]
STAPLES = [
 ("White rice", "white rice"), ("Potatoes", "potatoes"), ("Rolled oats", "rolled oats"),
 ("Bananas", "bananas"), ("Ground beef", "ground beef"), ("Ground turkey", "ground turkey"),
 ("Canned tuna", "canned tuna"), ("Canned chicken", "canned chicken"),
 ("Black beans", "black beans"), ("Lentils", "lentils"), ("Eggs", "eggs"),
 ("Fresh finfish", "fresh finfish"), ("Coconut oil", "coconut oil"),
 ("Olive oil", "olive oil"), ("Avocado", "avocado"),
]


def seed():
    password = os.environ.get("ATHLETE_ADMIN_PASSWORD")
    username = os.environ.get("ATHLETE_ADMIN_USERNAME", "admin")
    if not password or len(password) < 12:
        raise ValueError("Set ATHLETE_ADMIN_PASSWORD to at least 12 characters before seeding")
    raw_allergens = os.environ.get("ATHLETE_ADMIN_ALLERGENS")
    allergens = [item.strip().lower() for item in (raw_allergens or "").split(",") if item.strip()]
    if len(allergens) != len(set(allergens)):
        raise ValueError("ATHLETE_ADMIN_ALLERGENS must contain unique entries")
    private_file = os.environ.get("ATHLETE_BASELINES_FILE")
    personal_exercises = []
    if private_file:
        data = json.loads(Path(private_file).read_text())
        personal_exercises = data["exercises"]
        if any(not isinstance(item.get("name"), str) or item.get("category") not in ("upper", "lower", "core") or
               not isinstance(item.get("equipment_notes", ""), str) for item in personal_exercises):
            raise ValueError("Invalid private exercise baseline file")
    initialize()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if row:
            admin_id = row["id"]
            existing = db.execute("SELECT role,blocked_allergens_json FROM users WHERE id=?", (admin_id,)).fetchone()
            if existing["role"] != "admin":
                raise ValueError("The admin username belongs to a member")
            withdrawn = db.execute(
                "SELECT 1 FROM privacy_choices WHERE user_id=? AND purpose='allergens' AND enabled=0",
                (admin_id,),
            ).fetchone()
            if json.loads(existing["blocked_allergens_json"]) != allergens and not withdrawn:
                raise ValueError("Admin allergen shield already set; change the environment value back")
        else:
            admin_id = next_account_id(db)
            db.execute(
                "INSERT INTO users(id,username,password_hash,role,blocked_allergens_json) VALUES(?,?,?,?,?)",
                (admin_id, username, PasswordHash.recommended().hash(password), "admin", json.dumps(allergens)),
            )
            if allergens:
                db.execute("INSERT INTO privacy_choices(user_id,purpose,enabled,revision) VALUES(?,'allergens',1,1)",
                           (admin_id,))
        for name, category, notes in EXERCISES:
            db.execute("INSERT OR IGNORE INTO exercises(user_id,name,category,equipment_notes) VALUES(?,?,?,?)",
                       (admin_id, name, category, notes))
        for item in personal_exercises:
            db.execute("INSERT OR IGNORE INTO exercises(user_id,name,category,equipment_notes) VALUES(?,?,?,?)",
                       (admin_id, item["name"], item["category"], item.get("equipment_notes", "")))
        for name, ingredients in STAPLES:
            db.execute("INSERT OR IGNORE INTO meal_presets(user_id,name,ingredients_text,cost_tier,is_allergen_safe) VALUES(?,?,?,?,?)",
                       (admin_id, name, ingredients, "budget", 0))
        for name in ("Coconut oil", "Olive oil"):
            db.execute("UPDATE meal_presets SET calories=120 WHERE user_id=? AND name=? AND calories IS NULL",
                       (admin_id, name))
    print("Admin account and baseline entries ready.")


if __name__ == "__main__":
    try:
        seed()
    except ValueError as error:
        sys.exit(str(error))
