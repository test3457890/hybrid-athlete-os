# Transparency, Incomplete-Data Explanations, and User-Controlled Exports

This document summarizes the non-diagnostic summary and local export additions in this phase.

## Form Lab movement summary (`frontend/src/formMetrics.js`, `FormLab.jsx`)

- `summarizeMovementSession(state, exercise)` returns:
  - `visibleRepEstimate`, `sampledFrames`, `visibleFrames`, `visibilityRatio`, `completeness` (`no-frames`, `no-visible-landmarks`, `partial-visibility`, or `observed`), and a neutral plain-language `explanation`.
  - `estimateNotice`: *"Visible movement estimate from 2D camera landmarks only. Does not certify exercise form, diagnose conditions, or guarantee injury prevention."*
- **Export movement summary (JSON)** downloads the local summary via browser `Blob` with zero network calls and stays disabled while `sampledFrames === 0`.

## Readiness summary and CSV export (`backend/app/readiness.py`)

- `GET /api/readiness/summary` (authenticated, user-scoped): reports `entry_count`, `missing_optional_fields` (`rhr_7d`, `body_battery`, `sleep_score`), `rhr_baseline_ready`, `rhr_entries_present`, neutral `incomplete_data_explanations`, and a non-medical disclaimer.
- `GET /api/readiness/export.csv` (authenticated, user-scoped): downloads `readiness-checkins.csv` with spreadsheet formula-prefix neutralization (`=`, `+`, `-`, `@`, `\t`, `\r`).

## Boundaries

- Missing fields are reported as blank/incomplete and never imputed or diagnosed.
- No restrictive dietary guidance, medical diagnosis, injury-prevention guarantee, or form certification is provided.
- All files touched by open PRs `#30`, `#31`, and `#33` were left unmodified.
