# P4 — Export and Quality Assurance (Increment)

Date: 2026-12-26

## Existing/kept
- Export QA (`app/pipeline/qa.py`): ffprobe metadata, video/audio stream presence, duration check, aspect check, blackdetect, silencedetect, volumedetect, ffmpeg decode check, caption safe-area heuristic.
- QA endpoints: `POST /api/exports/{id}/qa`, `GET /api/exports/{id}/qa`; report saved as `.qa.json` next to export.
- Dashboard QA button in clip detail.

## P4 hardening in this pass
- Constrained `POST /api/clips/{id}/import-final-path` to allowed storage roots (path traversal/arbitrary file access mitigation).
- Render sanity check added in pipeline (duration/stream presence warning).
- Subtitle normalization hardened (overlap/long cue guard).

## Limits
- QA is not a forced blocking gate before approval (UI shows QA; policy can be tightened later).
- Loudness/black/silence thresholds are coarse heuristics.
- No burn-in subtitle legality/readability render test.
- No social-platform-specific encoding profiles beyond aspect renders.
