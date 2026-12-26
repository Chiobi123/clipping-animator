# Application Architecture (Milestone 1)

## Stack
- Backend: Python 3.12 + FastAPI + Uvicorn (local only, 127.0.0.1)
- DB: SQLite (database/app.db, WAL) for videos/jobs/transcripts/scenes/clips/exports/approvals/logs/settings
- Frontend: static HTML/CSS/JS served by FastAPI (frontend/)
- Worker: in-process single-thread background worker (one heavy job at a time), DB-persisted queue, stale-job recovery on restart

## Structure
- app/main.py - FastAPI app + static frontend + startup
- app/config.py - env/.env settings
- app/db.py - SQLite schema/helpers
- app/routers/ - system, videos, jobs, clips, approvals
- app/services/ - storage, jobs/queue, pipeline orchestrator
- app/pipeline/ - ffmpeg, transcribe, analyze, metadata, handoff
- frontend/ - index.html, styles.css, app.js
- storage/ - originals/transcripts/analysed/generated_clips/approved/published/tmp
- workflows/ - n8n proposal JSON (not imported)
- configuration/ - .env.example (+ local .env gitignored)

## Boundaries
- Frontend talks only to FastAPI API.
- Processing logic in app/pipeline/* and app/services/pipeline.py (no UI coupling).
- DB access via app/db.py.
- Storage file serving restricted to storage root (path traversal blocked).
- Ollama/n8n optional; core pipeline works without them.


## Milestone 3 update
- New module: `app/pipeline/visual.py` (OpenCV frame sampling).
- Intelligence package extended with multimodal coverage/confidence fields.
- Genuine Faster-Whisper inference validated on controlled synthetic speech (cached `base.en`, CPU/int8, local_files_only). `av` pinned to 13.x for compatibility.

## Milestone 4 update
- New modules: `app/pipeline/subtitles.py`, `app/pipeline/editing.py`, `app/pipeline/qa.py`.
- Handoff v2 package: subtitles SRT+ASS, editing/crop/audio JSON, thumbnail, instructions.
- New endpoints: `/api/clips/{id}/handoff`, `/api/exports/{id}/qa` (POST/GET).
- Export QA is measured (ffprobe/ffmpeg) and does not auto-approve.
