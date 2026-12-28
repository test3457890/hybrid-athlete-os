# Hybrid Athlete OS

Local training app in active development. See the [data inventory](docs/privacy/DATA-INVENTORY.md), [draft counsel package](docs/privacy/COUNSEL-REVIEW.md), and [release blockers](docs/privacy/RELEASE-BLOCKERS.md). The FastAPI backend has SQLite accounts, admin/member roles, single-use invites, workouts with set history and volume comparisons, opt-in squad feeds, food logs with ingredient screening, event fueling plans, manual readiness check-ins, exports, and optional Ollama chat. The React UI exposes these workflows.

The **Form Lab** runs MediaPipe Pose Landmarker in your browser for live camera squat, push-up and lunge estimates. It counts visible complete down/up movements using a side view and two stable frames per position. Uploaded video review is a Pro entitlement; playback shows a local movement count, a visible-frame tally and observed timestamps. Seeking resets the analysis; missed or obscured reps are not counted. Files and camera frames remain on your device. These 2D estimates cannot certify proper form or prevent injury. The app serves the model and WebAssembly itself. Install the pose model as described below to enable camera and video analysis. The Free plan includes 10 local coach messages each UTC week and live Form Lab. Pro adds unlimited local coach messages and uploaded video review; it still requires a running local Ollama model for chat. Free members can use all other existing logs and workouts.

The live camera stops when the app is sent to the background or you leave Form Lab. Camera permission and model loading have time limits; late camera/model resources are released if a request finishes after its timeout.

**Pro launch price proposal:** $7.99 per month or $59.99 per year. Prices shown in the app are suggestions until you create your own billing accounts and matching products. Web checkout is sandbox-only and needs test credentials, test prices, a webhook secret and a return origin. Live checkout is disabled. Native App Store and Play Store subscriptions are not implemented; neither account exists yet. The web checkout does not appear inside native wrappers.

[View screenshots of the app](docs/screenshots/README.md) captured with disposable demo data.

**Current limits:** The PWA caches the interface. Opt-in encrypted offline energy check-ins, workout sets and multi-set sessions, and labeled meals can be synced after reconnecting. Photo scans still require a reachable server. Import exported FIT, TCX and GPX activities as private workout summaries. Automatic wearable syncing and native mobile health plugins are planned. The Garmin Personal API offers a one-time raw preview, with no automatic mapping into readiness. Vision scans, image generation, and speech require separately installed local models and have not been integration tested with a running model. The food ingredient screen is a conservative text check, not a guarantee of safety.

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
uvicorn app.main:app --reload --host 127.0.0.1 --no-access-log
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

### Windows PowerShell

From the repository root in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
$env:ATHLETE_JWT_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
$env:ATHLETE_ADMIN_PASSWORD = "choose-a-unique-password-at-least-12-characters"
$env:ATHLETE_ADMIN_ALLERGENS = "your,private,allergen,list"
# Optional: point to the private baseline file downloaded outside the repository.
$env:ATHLETE_BASELINES_FILE = "C:\path\to\Hybrid Athlete Private Baselines.json"
cd backend
python -m app.seed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --no-access-log
```

In a second PowerShell window, enter the repository's `frontend` folder and run `npm install` then `npm run dev`. The local admin’s allergen list is optional. Keep any private value in your shell environment. If you do not have a private baseline file, omit the `ATHLETE_BASELINES_FILE` line. Do not save passwords, allergens, or private records in the repository.

Set `ATHLETE_ADMIN_ALLERGENS` before the first seed only if the local admin explicitly wants ingredient screening. The local admin can clear the list in the Privacy Center. Optionally set `ATHLETE_BASELINES_FILE` to a private local JSON file containing `{"exercises":[{"name":"Example","category":"upper","equipment_notes":"Private notes"}]}`. Keep that file outside the repository; the seed adds entries without replacing existing ones.

Open the local URL printed by Vite. Sign in as `admin` with the password set above; generate an invite for each friend. The first registration uses the invite once. For a later backend restart, set the **same** `ATHLETE_JWT_SECRET` again if you need existing tokens to remain valid. Keep secrets outside version control; a fresh secret will sign out existing sessions. SQLite data lives in `data/athlete.db` by default. Set `ATHLETE_DB_PATH` to override.

## Privacy controls and Form Lab assets

Sign in and open **Privacy Center** to grant or withdraw each optional account choice. Workout logging and the exercise library are available with optional choices off. Before restoring a personal backup, enable the purposes for any meals, readiness entries or coach history it contains. The restore never applies account choices from the backup. The Privacy Center also provides archive download and password-confirmed removal of live account data and that account’s queued entries on the current device.

The server runs local retention on startup and daily. Run `python -m app.retention` from `backend` to run it on demand. If you opt into the managed backup folder, set `ATHLETE_MANAGED_BACKUP_PATH` to a dedicated backup directory. It prunes regular files named `athlete-snapshot-YYYYMMDDTHHMMSSZ.zip` after 30 days using file modification time. The app does not create host snapshots. See the [retention schedule](docs/privacy/COUNSEL-REVIEW.md#data-retention-schedule) before backing up or restoring a server.

For Form Lab, install the MediaPipe [Pose Landmarker Lite model](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task) as `frontend/public/pose/pose_landmarker_lite.task` before starting the app or building a native wrapper. The build copies WASM from the installed MediaPipe package. It serves these assets on demand without fetching from a CDN at runtime. Use an independently verified model artifact when packaging for distribution. The public build and tests can run without the model, with pose analysis unavailable in that case.

## Verify Phase 1

```bash
cd backend
python -m pytest -q
curl http://127.0.0.1:8000/api/health
```

The seed command is safe to rerun: it preserves the existing admin password and any edited entries. It never creates a default password. Member allergen entries are stored separately. Keep the local server and backups secured because they contain health data.

Use Privacy Center → Download account archive to export your account's structured JSON and locally stored images in one ZIP file (50 MB maximum). To import personal logs into an account with no existing personal logs, use Readiness → Restore personal records with a JSON backup (5 MB maximum). The importer remaps exercise, workout, and meal IDs to the receiving account, checks ingredients against its current allergen shield, and refuses repeat imports. It does not restore images, photo scans, squad membership, passwords, account settings, or vector embeddings. A ZIP archive must be preserved separately; automatic archive restoration is not available.

## Optional local coach

Run [Ollama](https://docs.ollama.com/) locally and install a model matching `ATHLETE_OLLAMA_MODEL` (defaults to `gemma4:12b`). Install `backend/requirements-ai.txt` for local Chroma vector retrieval and pull `nomic-embed-text` for embeddings. If Chroma or its embedding model is unavailable, the coach uses the latest five account-specific records. The chat model is required; requests return a clear error when it is unavailable. The coach never sends data to a cloud fallback.

If you enable AI memory, use Settings to download your own coach conversation `.jsonl` and Ollama `Modelfile` for optional local experiments. Review generated responses and personal details before using them as training data. This export contains coaching exchanges only; the separate Readiness backup covers workout and food records. It does not train a model automatically.

For voice transcription and synthesis, install `backend/requirements-voice.txt`, install the desired faster-whisper model on the same machine in advance, set `HF_HUB_OFFLINE=1` for the server after installing the Kokoro assets locally, and install the system speech dependency required by Kokoro (for example `espeak-ng`). Voice recordings are discarded after transcription. Browser microphone permission is requested only when you choose Dictate.

For food photos, use the optional local Ollama vision model. Scans remain flagged as unverified and are never silently copied into the food log. Scan images are stored under `data/photos/<user id>/` and can be deleted through `DELETE /api/nutrition/photo-scan/{id}`.

For generated illustrations, configure `ATHLETE_COMFY_WORKFLOW` with the absolute path to an exported ComfyUI API workflow JSON and `ATHLETE_COMFY_TEXT_NODE` with the workflow's positive prompt node ID. Set `ATHLETE_COMFY_URL` when the service is not on localhost port 8188. Output PNGs are stored per user under `data/generated_images/`. Generated exercise form images can be inaccurate; use the linked instructor videos as a reference.

The photo scan displays an unverified calorie range, fluid estimate (ml and fl oz), and macro estimates. To save a meal, fill in the actual complete ingredients and values you verified from its label or recipe, then check the label and cross-contact confirmation. The model's guesses are never automatically written into the food log.

## Update a Windows source checkout

For a Windows Git checkout, stop the local frontend and backend or stop the Compose services before applying an update. Export or back up local data first. The updater only advances the checkout. Restart with the setup commands above, or run `docker compose up --build -d` again for Compose. Your environment files and saved SQLite or volume data are outside the update unless tracked in Git.

Run these from the project folder. The first command checks the official GitHub repository. The second applies a fast-forward to a clean `main` checkout.

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File scripts/update-source.ps1
powershell -NoProfile -ExecutionPolicy RemoteSigned -File scripts/update-source.ps1 -Apply
```

Keep a normal Git clone for source updates. If you use a downloaded ZIP, get a fresh source copy and move your own settings and data using this project's backup instructions.

## Docker

Set `ATHLETE_JWT_SECRET`, `ATHLETE_ADMIN_PASSWORD`, and `ATHLETE_ADMIN_ALLERGENS` in your shell (as in the local setup above), then run:

```bash
docker compose up --build -d
docker compose exec backend python -m app.seed
```

Open `http://127.0.0.1:5173`. Docker data is stored in named volumes. The Ollama image starts a local service but you must pull the desired models yourself. For mobile experiments, run `npm run build` inside `frontend`, then use Capacitor's `npx cap add android` or `npx cap add ios` on a computer with the corresponding SDK. Native platforms and health plugins have not yet been generated.

## Platforms and billing setup

On Windows and Linux, run the local server and open the web app in a modern desktop browser. On Android, iPhone and iPad, the responsive web interface can run in a browser or be added to the home screen after you deploy an HTTPS instance reachable by the device. A local Vite server on your computer is not automatically reachable from another device. Camera access requires HTTPS or localhost. Native macOS and Windows installers are not provided.

### Generate native development projects

Native WebViews require an HTTPS backend that the phone can reach; `127.0.0.1` on a phone refers to the phone. This is a development scaffold, not a deployable paid app. Set a public HTTPS API origin when building the web assets, for example `VITE_API_BASE_URL=https://training.example.com` (use your own origin; the sample address is not a running service). It is embedded in the app bundle and is not a secret. The API address rejects cleartext HTTP and embedded credentials. Configure the backend with `ATHLETE_NATIVE_ORIGINS=capacitor://localhost,http://localhost` to allow the two exact native WebView origins; the backend does not enable this cross-origin access by default. Secure the server, TLS and database before exposing personal records.

On a computer with Android Studio and its SDK:

```bash
cd frontend
npm install
npx cap add android
npm run native:android
npx cap open android
```

On a Mac with Xcode for iPhone and iPad:

```bash
cd frontend
npm install
npx cap add ios
npm run native:ios
npx cap open ios
```

Set `VITE_API_BASE_URL` in the shell that runs the `native:*` command. The native build excludes the PWA service worker and copies web assets to the generated projects, then adds camera/microphone usage declarations. Run it again after web changes. GitHub Actions assembles an Android debug build and attempts an unsigned iOS Simulator build with a placeholder API address. These are not usable release builds and have not been tested on devices or signed for distribution. Native billing, HealthKit/Health Connect, device testing, developer accounts and store review remain outstanding. Android and iOS app stores require their own compliant digital subscription billing; this app hides web Stripe checkout in native wrappers.

For **web sandbox testing only**, create a Stripe test-mode workspace and test recurring products. Use an `sk_test_` key and test cards. Install `backend/requirements-billing.txt` and set these server-only environment variables: `ATHLETE_STRIPE_SECRET_KEY`, `ATHLETE_STRIPE_WEBHOOK_SECRET`, `ATHLETE_STRIPE_PRICE_MONTHLY`, `ATHLETE_STRIPE_PRICE_YEARLY`, `ATHLETE_WEB_ORIGIN` (the HTTPS origin without a path). Register the `/api/plans/stripe/webhook` endpoint in Stripe for `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`, and `customer.subscription.deleted`. Configure Stripe's customer portal, tax and merchant details in the dashboard. Do not commit secrets. A signed subscription event with a configured price activates Pro; a browser redirect does not. Exercise the subscription lifecycle in Stripe test mode. Live webhook events are rejected. Real payment activation needs a separate verified implementation and review of cancellation and refund flows. Never expose this development server or its database publicly without a production security and privacy review.

## Exercise videos

The exercise library includes external links for squat, deadlift, and bench press demonstrations from Starting Strength, plus row, push-up, seated leg press, and seated leg curl demonstrations from NASM. See [Exercise video references](EXERCISE%20VIDEOS.md) for direct links and variation notes. Videos require internet; the links do not run through the local coach. Training advice and generated exercise diagrams should be checked with a qualified trainer when technique is uncertain.

## Wearable status

In Readiness, enable wearable activity in the Privacy Center and choose a FIT, TCX or GPX export. The file is parsed in the app. Review the UTC date, activity type and available totals before saving. The backend stores the summary and a duplicate check ID in your private workout history. GPX imports use track timestamps for duration. GPS routes, heart-rate samples and original files stay on the device. Provider-specific file exports vary.

In Team mode, create a squad or join by private invite. Each invite expires in 24 hours, can be redeemed once, and is replaced when the owner creates a new one. Owners of existing squads can replace their original codes. Select the squad when starting a training session and opt in to completed-session sharing for that squad. The feed shows a username, date and workout type.

The Garmin preview exchanges a personal key for a short-lived token, reads the user's daily summary, Body Battery, sleep and heart-rate data, and discards the key and token. It is for individual personal use; it does not automatically save readiness. The manual check-in and CSV import work without a wearable connection. Google Health API v4 requires Google OAuth credentials and may require restricted-scope app verification. Health Connect and HealthKit require native Android/iOS builds and user permission. These integrations have not been connected or tested with actual devices.

## Offline check-ins

Choose the encrypted offline option and enter a separate passphrase of at least 12 characters. IndexedDB holds encrypted check-ins, workout sets or sessions, and labeled meals. It also holds a local entry ID, creation time and account ID or signed-out username to route the record. Build a session by adding sets, then encrypt and queue the session as one atomic entry (60 sets maximum). The passphrase and login token stay in memory. After signing back in with the matching account, unlock and sync; each entry carries a unique ID so retries do not duplicate it. A rejected entry stays in the queue while subsequent valid entries sync; unlock and explicitly discard the rejected entries when ready. Browser storage clearing or losing the passphrase permanently loses unsynced entries. The service worker caches interface assets only and does not cache authenticated API responses.

## Review checklist for the remaining work

- Extend the encrypted offline queue to nutrition photos and actionable per-entry error details.
- Integrate Google Health OAuth and native Health Connect/HealthKit with real devices and provider approvals.
- Map Garmin preview fields to readiness after verifying actual response shapes and consent.
- Run Ollama, Chroma, faster-whisper, Kokoro and ComfyUI against real local models; review model outputs for allergy and exercise safety.
- Verify installable native wrappers on machines with Android Studio and Xcode; Docker startup is checked in GitHub Actions.
