# Hybrid Athlete OS

Phase 1 foundation for a local training app. The FastAPI backend has SQLite accounts, admin/member roles, single-use registration invites, and seeded exercise and budget staple references. The React UI supports sign in and invite registration. Workout logging, nutrition tracking, AI coaching, PWA offline support, and wearable connections are **not implemented yet**.

## Requirements

- Python 3.12+ and Node.js 20.19+ (or 22.12+)
- Local machine for development; do not expose this development server to the public internet

## Run locally

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
export ATHLETE_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export ATHLETE_ADMIN_PASSWORD="choose-a-unique-password-at-least-12-characters"
export ATHLETE_ADMIN_ALLERGENS="your,private,allergen,list"
cd backend
python -m app.seed
uvicorn app.main:app --reload --host 127.0.0.1
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Set `ATHLETE_ADMIN_ALLERGENS` to the exact blocked ingredients for your admin account before the first seed. This list is immutable after account creation. Optionally set `ATHLETE_BASELINES_FILE` to a private local JSON file containing `{"exercises":[{"name":"Example","category":"upper","equipment_notes":"Private notes"}]}`. Keep that file outside the repository; the seed adds entries without replacing existing ones.

Open the local URL printed by Vite. Sign in as `admin` with the password set above; generate an invite for each friend. The first registration uses the invite once. For a later backend restart, set the **same** `ATHLETE_JWT_SECRET` again if you need existing tokens to remain valid. Keep secrets outside version control; a fresh secret will sign out existing sessions. SQLite data lives in `data/athlete.db` by default. Set `ATHLETE_DB_PATH` to override.

## Verify Phase 1

```bash
cd backend
python -m pytest -q
curl http://127.0.0.1:8000/api/health
```

The seed command is safe to rerun: it preserves the existing admin password and any edited entries. It never creates a default password. Member allergen entries are stored separately. Do not enter real health data yet; those workflows are planned for later phases.
