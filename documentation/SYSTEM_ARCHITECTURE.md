# System Architecture (proposed, hardware-aware)

## Design constraints (from audit)
- Windows 11, i5-7300U (2C/4T), 16 GB RAM, **no CUDA/GPU** (Intel HD 620 only).
- ~26 GB free on C: — disk is the limiting resource for video work.
- Docker + Docker Compose available and running.
- **n8n already running** at `127.0.0.1:5678` (separate project). **Ollama already running** at `127.0.0.1:11434` with small models.
- **CapCut Desktop 10.1.0.4336 installed** (primary finishing editor). No official CapCut desktop API assumed.
- Must not touch existing containers/volumes/configs. No paid mandatory deps. Human approval mandatory before any publish.

## Recommended architecture (MVP-first)

```
[Input: local file / permitted URL]
        |
        v
  n8n (orchestrator)  --- manual trigger / webhook / form
        |
        v
  Python worker (CLI/service)
    1. ingestion        -> validate, copy/download (yt-dlp where permitted)
    2. transcription    -> faster-whisper (CPU, int8/small) word timestamps + SRT
    3. analysis         -> scene detect (PySceneDetect/OpenCV) + transcript scoring
    4. clip_selection   -> score/rank segments, pick start/end with padding, metadata
    5. pre-processing   -> FFmpeg trim/normalize/resize/proxy + asset prep
        |
        v
  CapCut Handoff Package (per clip/job)
    - trimmed source clip + audio-normalized version
    - subtitles.srt / .ass
    - edit_instructions.md (cuts, captions, zoom, transitions, music cue, export preset)
    - metadata.json (title/description/hashtags)
        |
        v
  CAPCUT DESKTOP (primary professional finishing)
    - subtitle styling / animated captions
    - transitions / effects / zoom
    - background music / final visual enhancements
    - user exports final render
        |
        v
  storage/approved/  (exact final exported render)
        |
        v
  Review / Human approval gate  <-- REQUIRED
    - preview final render + metadata
    - Approve / Reject / Request changes
    - any post-approval change invalidates approval
        |
        v (approved only, exact approved render)
  publishing adapters (per-platform) -> upload via official APIs
        |
        v
  storage/published/ + publish log/status
```

## Component roles (division of responsibility)
- **Python:** video analysis, clip selection, timestamp generation, content intelligence, clip metadata, handoff-package generation.
- **Faster-Whisper:** transcription, word-level timestamps, subtitle generation.
- **PySceneDetect + OpenCV:** scene detection, visual analysis.
- **FFmpeg:** preliminary trimming, conversion, resizing, audio preparation, background processing (not the final creative editor).
- **CapCut Desktop (primary):** professional editing/finishing — subtitle styling, animated captions, transitions, effects, zoom, background music, final visual enhancements. No internal app files modified.
- **n8n:** workflow orchestration, job management, notifications, approval workflow. Reuse existing instance.
- **Ollama (existing, local):** AI-generated titles, captions, descriptions, content recommendations.
- **Docker:** isolates services. Do NOT create a second n8n/ollama. Add new services only via a separate compose file/ports if needed.
- **PostgreSQL:** only when job/clip/publish state outgrows JSON files (image already present).
- **Redis:** only when concurrent workers/queues are needed (not MVP).

## CapCut integration rule
- Prefer safe handoff package (supported/manual import). Do not assume official desktop API.
- Optional draft-project generation is experimental only after explicit permission + backup + open-test.
- If CapCut automation fails, fallback = organized assets + edit sheet + manual export back to dashboard; rest of system continues.

## Platform export presets (FFmpeg pre-processing / CapCut export targets)
- Vertical 9:16: 1080x1920 (TikTok/Reels/Shorts)
- Square 1:1: 1080x1080
- Landscape 16:9: 1920x1080
- Subtitle styles: SRT sidecar always kept; ASS optional; CapCut caption styling for final.

## Data & storage layout
- `storage/originals/` source files (never edited in place)
- `storage/transcripts/` JSON/SRT/VTT
- `storage/analysed/` scene + scoring manifests
- `storage/generated_clips/` pre-processed clips + CapCut handoff packages
- `storage/approved/` human-approved final renders only
- `storage/published/` published artifacts + receipts
- `database/` (JSON/SQLite for MVP; Postgres later)

## Safety / compliance gates
- No download/processing of content without rights/permission.
- No external upload without explicit per-clip human approval of the exact final render.
- CapCut does not bypass approval. Post-approval edits invalidate approval.
- Secrets in `.env` (gitignored), never in code/logs/docs.
- Publishing adapters disabled until credentials are explicitly provided and tested.

## What to avoid
- No n8n + Zapier duplication.
- No second n8n/ollama container on conflicting ports.
- No paid mandatory APIs/models.
- No Redis/Postgres until justified.
- No undocumented CapCut draft generation without permission + backup + verification.
