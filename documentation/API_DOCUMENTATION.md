# API Documentation (Milestone 1)

Base: http://127.0.0.1:8765

## System
- GET /api/system/health - health + storage check + settings (no secrets)
- GET /api/system/storage - disk info + drive discovery + storage check
- GET /api/system/services - ffmpeg/ollama/n8n reachability
- GET /api/system/overview - counts

## Videos / ingestion
- GET /api/videos - list
- GET /api/videos/{id} - detail (+clips/jobs/transcripts)
- POST /api/videos/upload (multipart: file, auto_process)
- POST /api/videos/local (form: path, auto_process)
- POST /api/videos/url (form: url, auto_process) - yt-dlp
- POST /api/videos/synthetic (form: duration, auto_process) - safe demo
- POST /api/videos/{id}/process - queue processing

## Jobs
- GET /api/jobs / GET /api/jobs/{id} (includes recent logs)
- POST /api/jobs/{id}/cancel
- GET /api/logs?job_id=

## Clips
- GET /api/clips / GET /api/clips/{id}
- GET /api/clips/{id}/preview - video stream
- GET /api/clips/{id}/download-source
- GET /api/exports/{id}/file

## Approval
- POST /api/clips/{id}/import-final (multipart: file, note)
- POST /api/clips/{id}/import-final-path (form: path, note)
- POST /api/clips/{id}/approve (form: export_id, note)
- POST /api/clips/{id}/reject (form: note)
- GET /api/clips/{id}/approval-status
- GET /api/approvals

## Notes
- Real (non-synthetic) ingestion blocked when disk free < MIN_FREE_GB_REAL.
- File serving restricted to configured/legacy storage roots.
- Storage root precedence: CLIP_STORAGE_ROOT > STORAGE_ROOT > project default.
