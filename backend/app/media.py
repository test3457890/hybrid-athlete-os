import base64
import hashlib
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .coach import ollama
from .database import connect, database_path
from .nutrition import allergen_flags


class Photo(BaseModel):
    image_base64: str = Field(max_length=11_000_000)


class Visual(BaseModel):
    kind: str = Field(pattern=r"^(exercise|meal|badge)$")
    prompt: str = Field(min_length=3, max_length=500)


def data_dir():
    root = database_path().parent
    root.mkdir(parents=True, exist_ok=True)
    return root


def comfy_request(path, body=None, timeout=10):
    base = os.environ.get("ATHLETE_COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
    if not (base.startswith("http://127.0.0.1:") or base.startswith("http://localhost:") or
            base.startswith("http://comfyui:")):
        raise HTTPException(503, "Image service must be local")
    try:
        request = urllib.request.Request(base + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"} if body is not None else {})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(6_000_001)
    except (urllib.error.URLError, TimeoutError) as error:
        raise HTTPException(503, "Local image service unavailable") from error


from .privacy import optional_access, require

def mount(app, current_user):
    photos_access = optional_access(current_user, "photos")
    visuals_access = optional_access(current_user, "visuals")


    @app.post("/api/nutrition/photo-scan")
    def photo_scan(item: Photo, user=Depends(photos_access)):
        try:
            image = base64.b64decode(item.image_base64, validate=True)
        except ValueError:
            raise HTTPException(422, "Invalid image encoding") from None
        if len(image) > 8_000_000 or len(image) < 16:
            raise HTTPException(413, "Image must be between 16 bytes and 8 MB")
        kind = ".png" if image.startswith(b"\x89PNG\r\n\x1a\n") else ".jpg" if image.startswith(b"\xff\xd8\xff") else None
        if kind is None:
            raise HTTPException(422, "Only PNG and JPEG images are supported")
        result = ollama("/api/chat", {
            "model": os.environ.get("ATHLETE_OLLAMA_MODEL", "gemma4:12b"), "stream": False,
            "format": "json",
            "messages": [{"role": "user", "content":
                          "Describe visible food and return JSON with items (string array), "
                          "calories_min, calories_max, fluid_ml, protein_g, carbs_g, fat_g. "
                          "Estimates are uncertain. Do not claim ingredients or allergens are verified.",
                          "images": [item.image_base64]}],
        })
        try:
            parsed = json.loads(result["message"]["content"])
            if not isinstance(parsed, dict) or not isinstance(parsed.get("items"), list):
                raise ValueError("Expected a food estimate object")
            if len(parsed["items"]) > 30 or any(not isinstance(name, str) or len(name) > 100 for name in parsed["items"]):
                raise ValueError("Invalid food item list")
            for field, maximum in (("calories_min", 10000), ("calories_max", 10000),
                                   ("fluid_ml", 10000), ("protein_g", 1000),
                                   ("carbs_g", 1000), ("fat_g", 1000)):
                value = parsed.get(field)
                if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or
                                          not math.isfinite(value) or value < 0 or value > maximum):
                    raise ValueError("Invalid estimated nutrition")
            if (parsed.get("calories_min") is not None and parsed.get("calories_max") is not None and
                    parsed["calories_min"] > parsed["calories_max"]):
                raise ValueError("Invalid calorie range")
            names = parsed["items"]
        except (KeyError, TypeError, ValueError):
            raise HTTPException(503, "Vision model did not return valid food JSON") from None
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require(db, user["id"], "photos", user["privacy_revision"])
            blocked = json.loads(db.execute("SELECT blocked_allergens_json FROM users WHERE id=?",
                                            (user["id"],)).fetchone()[0])
            flags = allergen_flags(" ".join(names), blocked)
            cursor = db.execute(
                """INSERT INTO photo_food_scans(user_id,timestamp,image_path,detected_items_json,
                   calories_min,calories_max,fluid_ml,protein_g,carbs_g,fat_g,allergen_flag)
                   VALUES(?,?,?,?,?,?,?,?,?,?,1)""",
                (user["id"], datetime.now(UTC).isoformat(), None, json.dumps(names),
                 parsed.get("calories_min"), parsed.get("calories_max"), parsed.get("fluid_ml"),
                 parsed.get("protein_g"), parsed.get("carbs_g"), parsed.get("fat_g")),
            )
            scan_id = cursor.lastrowid
            path = data_dir() / "photos" / str(user["id"]) / f"{scan_id}{kind}"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(image)
            db.execute("UPDATE photo_food_scans SET image_path=? WHERE id=?", (str(path), scan_id))
        return {"id": scan_id, "items": names, "estimated": parsed,
                "blocked_matches": flags, "allergen_flag": True,
                "requires_label_check": True, "source": "generated_by_local_model"}

    @app.post("/api/visuals", status_code=201)
    def generate_visual(item: Visual, user=Depends(visuals_access)):
        workflow_path = os.environ.get("ATHLETE_COMFY_WORKFLOW")
        text_node = os.environ.get("ATHLETE_COMFY_TEXT_NODE")
        if not workflow_path or not text_node:
            raise HTTPException(503, "Configure a local ComfyUI API workflow and its text node")
        key = hashlib.sha256(f"{user['id']}:{item.kind}:{item.prompt}".encode()).hexdigest()
        destination = data_dir() / "generated_images" / str(user["id"]) / f"{key}.png"
        if destination.exists():
            return {"image_id": key, "cached": True}
        try:
            workflow = json.loads(Path(workflow_path).read_text())
            workflow[text_node]["inputs"]["text"] = item.prompt
        except (OSError, KeyError, ValueError, TypeError):
            raise HTTPException(503, "Invalid local ComfyUI workflow or text node") from None
        try:
            queued = json.loads(comfy_request("/prompt", {"prompt": workflow}))
            prompt_id = queued["prompt_id"]
            for _ in range(30):
                time.sleep(1)
                history = json.loads(comfy_request("/history/" + urllib.parse.quote(prompt_id)))
                if prompt_id in history:
                    outputs = history[prompt_id].get("outputs", {})
                    images = [image for node in outputs.values() for image in node.get("images", [])]
                    if not images:
                        raise HTTPException(503, "Image workflow produced no image")
                    info = images[0]
                    query = urllib.parse.urlencode({"filename": info["filename"],
                        "subfolder": info.get("subfolder", ""), "type": info.get("type", "output")})
                    image = comfy_request("/view?" + query)
                    if len(image) > 6_000_000 or not image.startswith(b"\x89PNG\r\n\x1a\n"):
                        raise HTTPException(503, "Image output is not a valid small PNG")
                    with connect() as db:
                        db.execute("BEGIN IMMEDIATE")
                        require(db, user["id"], "visuals", user["privacy_revision"])
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(image)
                    return {"image_id": key, "cached": False}
            raise HTTPException(503, "Image generation timed out; check the local ComfyUI queue")
        except (KeyError, TypeError, ValueError):
            raise HTTPException(503, "Image service returned an invalid response") from None

    @app.delete("/api/nutrition/photo-scan/{scan_id}")
    def delete_photo(scan_id: int, user=Depends(current_user)):
        with connect() as db:
            row = db.execute("SELECT image_path FROM photo_food_scans WHERE id=? AND user_id=?",
                             (scan_id, user["id"])).fetchone()
            if not row:
                raise HTTPException(404, "Scan not found")
            db.execute("DELETE FROM photo_food_scans WHERE id=? AND user_id=?", (scan_id, user["id"]))
        if row["image_path"]:
            Path(row["image_path"]).unlink(missing_ok=True)
        return {"deleted": True}

    @app.delete("/api/visuals")
    def clear_visuals(user=Depends(current_user)):
        folder = data_dir() / "generated_images" / str(user["id"])
        count = 0
        if folder.exists():
            for path in folder.glob("*.png"):
                path.unlink()
                count += 1
        return {"deleted": count}

    @app.get("/api/visuals/{image_id}")
    def visual(image_id: str, user=Depends(current_user)):
        if len(image_id) != 64 or any(char not in "0123456789abcdef" for char in image_id):
            raise HTTPException(404, "Image not found")
        path = data_dir() / "generated_images" / str(user["id"]) / f"{image_id}.png"
        if not path.exists():
            raise HTTPException(404, "Image not found")
        return FileResponse(path, media_type="image/png")
