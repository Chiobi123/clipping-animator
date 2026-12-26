# Git Version Control Guide

## Purpose
Local-only Git baseline for source code and documentation. No GitHub push, no remotes.

## Repository
- Path: `AI_VIDEO_CLIPPING_SYSTEM/` (repo root = this project folder only)
- Branch: `main`
- Initial baseline: Milestones 1–5 stable local state

## What is tracked
- `app/` source (FastAPI, pipeline, intelligence, services, routers)
- `frontend/` (dashboard)
- `tests/` (synthetic test suites + small controlled fixture `controlled_speech.wav`)
- `documentation/`
- `configuration/.env.example` (template only)
- `workflows/` (n8n proposal JSON)
- `requirements.txt`, `run.py`, `.gitignore`

## What is NOT tracked (must never be committed)
- `configuration/.env` (secrets/local config)
- `database/*.db*` (SQLite DB/WAL/SHM)
- `storage/` (originals, generated clips, transcripts, approved/published, tmp)
- `logs/`
- Python caches/venvs (`__pycache__`, `.venv`, etc.)
- model caches/downloads
- OS/editor junk, backups
- generated media artifacts (e.g. test mp4 exports)

See `.gitignore` for the full rules.

## Safety checks before any commit
1. `git status --short` — confirm no `.env`, `.db`, `storage/`, `logs/`, media dumps.
2. `git diff --cached --name-only` — review staged files.
3. Scan for secrets (do not print values): search for `sk-`, `AIza`, `BEGIN PRIVATE KEY`, `AKIA`, tokens.
4. Confirm storage root is outside repo (`C:\AI_VIDEO_CLIPPING_STORAGE` by default).

## Normal local workflow
```bat
git status
git add <files>
git commit -m "describe change"
```
- Do not push. Do not add remotes without explicit permission.
- Do not commit real videos, DBs, exports, logs, or `.env`.

## Restore source code from Git
```bat
git clone <local-path-to-repo> AI_VIDEO_CLIPPING_SYSTEM_restored
# or
git checkout -- <file>
```
Then recreate local config:
```bat
copy configuration\.env.example configuration\.env
# edit CLIP_STORAGE_ROOT / model settings as needed
```

## Restore database from backup
1. Stop the app.
2. Copy backup `app.db` (and matching `-wal/-shm` if backed up together) into `database/`.
3. Start app and verify `/api/system/health` and `/api/system/overview`.

Manual backup location example: `C:\AI_VIDEO_CLIPPING_STORAGE\backups\db_YYYYMMDD_HHMMSS\`.

## Reconnect external storage root
1. Ensure storage folder exists (default `C:\AI_VIDEO_CLIPPING_STORAGE`).
2. Set in `configuration/.env`:
   ```
   CLIP_STORAGE_ROOT=C:\AI_VIDEO_CLIPPING_STORAGE
   ```
3. Restart app. Verify storage check in dashboard/health.
4. Do not lower `MIN_FREE_GB_REAL`.

## Recover after a failed update
1. Stop app.
2. Inspect damage: `git status`, `git log --oneline -5`.
3. Restore code: `git restore .` (discard uncommitted code changes) or `git checkout <known-good-commit>`.
4. Restore DB from backup if schema/data corrupted (do not use destructive migrations).
5. Reconnect `CLIP_STORAGE_ROOT` in `.env`.
6. Restart app; run synthetic smoke test and `python tests/test_intelligence_synthetic.py`.
7. If needed, restore full code folder from `AI_VIDEO_CLIPPING_SYSTEM_backup_m5_20261226`.

## Notes
- Keep `MIN_FREE_GB_REAL=30`.
- Never delete originals/approved exports.
- Do not start Milestone 6 changes without explicit instruction.