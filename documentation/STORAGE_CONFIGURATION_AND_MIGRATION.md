# Storage Configuration and Migration

## Current configuration (this machine)
- Storage root (configured): `C:\AI_VIDEO_CLIPPING_STORAGE` (set via `CLIP_STORAGE_ROOT` in `configuration/.env`)
- Database (separate): `AI_VIDEO_CLIPPING_SYSTEM/database/app.db`
- App code/config/docs: `AI_VIDEO_CLIPPING_SYSTEM/`
- Detected drives (2026-12-26): C:\ only (Fixed, NTFS, 511.33 GB total, ~24.8 GB free at inspection; varies)
- Existing cached Whisper model: `Systran/faster-whisper-base.en` in `C:\Users\pc\.cache\huggingface\hub\` (English-only). App default model is `small` (not cached).

## Why C: is used temporarily
- No external SSD/secondary drive is currently available.
- C: free space (~24-26 GB) is below the 30 GB safety reserve, so **real-video processing is blocked** until sufficient space is available.
- Synthetic demo processing works.

## Environment-variable precedence
1. `CLIP_STORAGE_ROOT` (preferred)
2. `STORAGE_ROOT` (legacy, supported for backward compatibility)
3. Default: `<project>/storage`

Only one storage root is active at a time. Do not configure two independent roots.
DB path is separate (`DB_PATH`, default `<project>/database/app.db`) and should remain separate from media storage.

## What the storage root contains
- originals/ (source videos; never modified)
- transcripts/
- analysed/
- generated_clips/ (pre-processed clips + CapCut handoff packages)
- approved/ (final imported renders)
- published/
- tmp/ (temporary; safe to clean when no job is running)
- models/ (optional, only if explicitly configured)

## External SSD setup (future)
1. Connect SSD and confirm drive letter/mount (example: `D:` — do not assume).
2. Create folder: `D:\AI_VIDEO_CLIPPING_STORAGE` (or your chosen name).
3. Stop the app.
4. Follow migration procedure below.
5. Set in `configuration/.env`:
   `CLIP_STORAGE_ROOT=D:\AI_VIDEO_CLIPPING_STORAGE`
6. Restart app. Verify `/api/system/storage` shows the new root.

## Safe migration procedure (no rebuild, no data loss)
1. **Stop the application** (close uvicorn process). Ensure no job is running.
2. **Back up the database**: copy `AI_VIDEO_CLIPPING_SYSTEM/database/app.db` (and `.db-wal`/`.db-shm` if present) to a safe backup location.
3. **Copy the storage directory** to the new drive (copy, not move first). Example (PowerShell):
   `Copy-Item -Path "C:\AI_VIDEO_CLIPPING_STORAGE\*" -Destination "D:\AI_VIDEO_CLIPPING_STORAGE\" -Recurse`
4. **Verify copied files** (recommended): compare file counts/sizes; optionally spot-check hashes for key files (originals, approved exports, handoff packages).
5. **Update env**: set `CLIP_STORAGE_ROOT` to the new path in `configuration/.env`.
6. **Restart the application**.
7. **Verify**: open dashboard; check `/api/system/storage`; confirm existing videos/clips/handoffs/approved exports are accessible. Run a synthetic demo.
8. **Keep the old storage directory** until migration is fully verified. Do not auto-delete.

Notes:
- Existing DB records may contain absolute paths from the old location. The app allows legacy project-storage paths for backward compatibility; copied files at the new root are used for new work. If you need full path remapping, do it as an explicit, reviewed script (not automatic).
- Migration does not require reinstalling the app or rebuilding the DB.

## Model storage / Faster-Whisper
- Existing HF cache: `C:\Users\pc\.cache\huggingface\hub\` (contains `models--Systran--faster-whisper-base.en`).
- Do not delete/move this cache automatically.
- To control model cache location, set `HF_HOME` (and optionally `HUGGINGFACE_HUB_CACHE`) in `.env` *before* downloading models. Leave unset to keep using existing cache.
- `base.en` is **English-only**. For non-English/multilingual use, use a multilingual model (e.g. `small`, `medium`) when disk budget allows.
- Real Whisper transcription requires the selected model to be available locally; app will not silently substitute mock for real transcription. Mock is clearly labelled and used only as fallback when model unavailable.

## Storage safety rules
- Keep `MIN_FREE_GB_REAL=30` (do not lower to force real-video processing).
- Do not auto-delete originals, approved exports, handoff packages, DB files, Docker volumes, or CapCut projects.
- Temp files may be cleaned only when confirmed unnecessary and no job is running.
- Do not `docker system prune` / delete Docker volumes/images as a "cleanup" shortcut.

## Troubleshooting
- **Real videos blocked:** check `/api/system/storage`; free space must be >= 30 GB on the storage drive.
- **Old clips not previewing after root change:** ensure old files still exist (legacy project `storage/` allowed) or migrate/copy fully.
- **Wrong drive after restart:** confirm `CLIP_STORAGE_ROOT` in `configuration/.env` and restart.
- **Model not found:** model not cached; either set WHISPER_MODEL to a cached model (`base.en` is cached) or download when disk is sufficient.
