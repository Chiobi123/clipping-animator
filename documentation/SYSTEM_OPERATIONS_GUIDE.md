# System Operations Guide

## Start / stop
- Start (from project root):
  ```bat
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
  ```
- Stop: Ctrl+C in the server terminal, or stop the uvicorn process. Avoid killing unrelated services.
- Health: `GET http://127.0.0.1:8765/api/system/health`
- Overview: `GET http://127.0.0.1:8765/api/system/overview`

## Normal synthetic test flow
1. Open dashboard at `http://127.0.0.1:8765`.
2. Ingest > Generate synthetic demo (or POST `/api/videos/synthetic`).
3. Wait for job done in Jobs/Queue.
4. Review clip in Clips > Details / handoff (scores, subtitles, recommendations, crop/audio).
5. Open handoff folder in CapCut Desktop manually; edit/export final MP4.
6. Review & Approval: import final export, Run QA, then Approve/Reject.
7. Re-run QA/approval status if file changes (fingerprint invalidation protects approval).

## Storage guard
- `MIN_FREE_GB_REAL=30` (do not lower). Real-video processing blocked below threshold.
- Synthetic processing allowed for tests.
- Change storage root via `.env` `CLIP_STORAGE_ROOT` only; restart app.

## Operational limits
- One heavy processing job at a time (worker lock).
- CPU-only Whisper (`base.en` cached, int8). No model downloads (`allow_download=False`).
- Ollama semantic hint optional/advisory; 1 bounded call/job; can be slow on CPU.
- Keep app local (`127.0.0.1`).

## Troubleshooting
- **Job failed after restart:** expected for interrupted running jobs; retry.
- **Real video blocked:** free disk or move `CLIP_STORAGE_ROOT` to larger drive; restart.
- **Whisper model unavailable:** app falls back to MOCK transcript (labeled). Do not auto-download.
- **Ollama unavailable:** semantic hints skipped; pipeline continues.
- **QA warnings/fails:** inspect report; fix export (audio/black/silence/aspect/duration) before approval.
- **Approval invalidated:** approved export changed/missing; re-import and re-approve explicitly.

## Logs / data locations
- App logs: `logs/`
- DB: `database/app.db`
- Storage: `C:\AI_VIDEO_CLIPPING_STORAGE\` (inputs, generated_clips, transcripts, approved, tmp)
- Handoff packages: inside each clip dir under `generated_clips/.../capcut_handoff/`

## Safety rules
- No real-video processing until disk guard passes.
- No model downloads.
- No Docker/n8n/Ollama config changes.
- No CapCut internal file modification.
- Never delete originals or approved exports.