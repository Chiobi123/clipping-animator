# Backup and Recovery

## Scope
Local MVP data safety for code, DB, config, and generated artifacts. No destructive operations.

## What to back up
- **Code/docs/config:** `AI_VIDEO_CLIPPING_SYSTEM/` (app, frontend, tests, documentation, configuration, .env, requirements, README)
- **Database:** `AI_VIDEO_CLIPPING_SYSTEM/database/app.db` (and WAL/SHM files if present)
- **Storage root (artifacts):** `C:\AI_VIDEO_CLIPPING_STORAGE\` (input_videos, generated_clips, transcripts, exports, approved, handoff packages)
- **Do not delete:** originals, approved exports, Docker volumes/images/caches, model caches.

## Manual backup (safe)
1. Stop heavy jobs (dashboard Jobs > Cancel running job) or stop app.
2. Copy code/docs/config to a dated backup folder (example already created: `AI_VIDEO_CLIPPING_SYSTEM_backup_m5_20261226`).
3. Copy `database/app.db` (+ `app.db-wal`/`app.db-shm` if present) to backup location.
4. Copy or snapshot `C:\AI_VIDEO_CLIPPING_STORAGE\` to another drive (preferred for real footage later).

PowerShell example (copy DB):
```powershell
$dst="C:\AI_VIDEO_CLIPPING_STORAGE\backups\db_$(Get-Date -Format yyyyMMdd_HHmmss)"
New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item "...\AI_VIDEO_CLIPPING_SYSTEM\database\app.db*" $dst
```

## Recovery
### App restart
- Start app: `python -m uvicorn app.main:app --host 127.0.0.1 --port 8765`
- On startup, stale `running` jobs are marked failed with message "Interrupted (app restart). Please retry." (see `app/services/jobs.py`).

### DB recovery
- Stop app.
- Replace `database/app.db` with known-good backup copy (also restore `-wal/-shm` if backed up together).
- Start app; verify `/api/system/health` and `/api/system/overview`.

### Storage recovery / migration
- Keep `CLIP_STORAGE_ROOT` pointing to the correct storage root.
- If moving to external SSD, copy entire storage root, update `.env` `CLIP_STORAGE_ROOT`, restart app.
- Do not lower `MIN_FREE_GB_REAL`.

### Failed job
- Job is marked `failed` with error message; video status set failed/cancelled as applicable.
- Originals/clips already written remain on disk. Retry by reprocessing video (creates new job).

## Verification after recovery
- `/api/system/health` returns ok.
- `/api/system/overview` counts match expectations.
- A synthetic test job completes.
- Existing clip/approval records still open. Approved export invalidation still works.