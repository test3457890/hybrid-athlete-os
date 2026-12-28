# Changelog

Development milestones for Hybrid Athlete OS (unreleased preview).

## Unreleased (2026-12-26)

- Added `summarizeMovementSession(state, exercise)` in `frontend/src/formMetrics.js` with neutral incomplete-data explanations (`no-frames`, `no-visible-landmarks`, `partial-visibility`, `observed`) and non-diagnostic estimate notices, plus synthetic unit tests in `frontend/src/formMetrics.test.mjs`.
- Wired live completeness explanation and a disabled-when-empty local JSON export button (`Export movement summary (JSON)`) into `frontend/src/FormLab.jsx`.
- Added authenticated, user-scoped `GET /api/readiness/summary` and `GET /api/readiness/export.csv` (with CSV formula neutralization) in `backend/app/readiness.py` and tests in `backend/tests/test_readiness.py`.
- Added `docs/TRANSPARENCY-AND-EXPORTS.md` and `docs/AI-HANDOFF.md`.
- Kept all files touched by open PRs `#30`, `#31`, and `#33` unmodified.
