# Codex review handoff

Review the current `main` branch of `test3457890/hybrid-athlete-os` against the project's original specification. Be strict about claims of completion: the app is a working local foundation with several integrations still pending.

## Run and check

1. Follow README setup with test-only values for `ATHLETE_ADMIN_PASSWORD`, `ATHLETE_ADMIN_ALLERGENS`, and a 32+ character `ATHLETE_JWT_SECRET`.
2. From `backend`, run `python -m pytest -q`. From `frontend`, run `npm install && npm run build && npm run test:e2e`.
   Also run `npm run test:form` and review the privacy and movement limitations of the new Form Lab.
3. Run `docker compose up --build -d backend frontend`, seed the admin inside the backend container, and verify both HTTP ports.
4. Check GitHub Actions App checks for backend, frontend, Docker smoke, and browser smoke jobs.
5. Use two invited accounts to test cross-account isolation on workouts, food, readiness, images, coach memory, squad feeds, and group coach.

## Safety and privacy

- The public repository intentionally excludes the user's specific lift records and blocked-allergen values. Admin allergens are provided locally at first seed; a private JSON file can add detailed exercise baselines.
- Never commit personal baselines, API keys, health exports, local SQLite databases, generated images, or bearer tokens.
- Ingredient text matching and vision results cannot certify allergy safety. Confirm labels and cross-contact risks.
- The local coach, photo recognition, voice, and visual endpoints require installed models or external local services. Their success with actual models has **not** been verified by CI.
- Offline storage requires explicit opt-in and a separate passphrase. Verify that offline entries are encrypted, account-scoped, and idempotent on replay.
- Free/Pro is server enforced for coach usage. Stripe web checkout requires credentials and signed webhook events before the app enables payments. Reject client-side entitlement changes, webhook replay/out-of-order changes, mismatched customers, and incorrect price IDs. Native store purchases and receipt verification are still missing.
- Live Form Lab and Pro video review use a browser-downloaded MediaPipe model; confirm camera tracks stop and uploaded video object URLs are revoked when leaving the screen. Verify three exercise cues against real movement with expert review before calling them form correction.
- Camera access and model startup have time limits and cleanup after late responses. Check visibility-change shutdown on real Android and iOS WebViews; CI tests the asynchronous disposal logic without physical camera hardware.

## Current implementation gaps

- Offline queue covers energy check-ins, single workout sets, multi-set sessions, and manually labeled meals; photos still require a reachable backend.
- Garmin Personal API returns a per-request raw preview only; data are not normalized into readiness or refreshed in the background.
- Google Health API v4 OAuth and native Android Health Connect / iOS HealthKit permissions and imports are not wired. Native projects need SDKs, provider credentials, and a public privacy-policy URL.
- Native scaffold includes explicit HTTPS API origin handling, exact WebView CORS origins and camera/microphone declarations. CI assembles Android debug and iOS Simulator builds with a placeholder server address; device runs, actual camera access, API connectivity and store submission still need verification. No developer billing accounts are configured.
- Group coach uses opted-in shared workout counts, not private fitness baselines.
- Chroma indexing occurs when the coach retrieves memory; it is optional and not an always-on background indexing service.
- Photo estimates are flagged unverified; the user can save a reviewed meal with separately entered verified ingredients and values. Model guesses do not become food logs automatically. Image generation depends on a user-supplied ComfyUI API workflow.
- Voice supports local clip transcription and answer playback when optional models are installed; continuous hands-free set logging is not complete.
- Personal JSON log restoration is available into an account with no existing personal logs, with remapped IDs and allergen checks. ZIP archive and image restoration is not implemented. Archive exports are limited to 50 MB of local images; JSON import to 5 MB. Validate restore against realistic historical exports.

## Review priorities

1. Audit auth, idempotency, SQLite migrations, and user ownership of every read/write path.
2. Challenge allergy screening with coconut milk, soy derivatives, unlabeled food, and photo guesses.
3. Test session diff math and fatigue warnings using multiple dates, weights, and exercise orderings.
4. Run real local Ollama/Chroma/ComfyUI/Whisper/Kokoro integration checks; exercise images require human form review.
5. Validate PWA installation and native wrapper builds on target devices before describing them as production ready.

Report failures with reproducible steps, file/line references, and a severity-ranked scorecard. Make fixes on a branch and keep the public repository free of personal health records.
