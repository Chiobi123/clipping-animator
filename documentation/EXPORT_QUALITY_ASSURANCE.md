# Export Quality Assurance (Milestone 4)

## Purpose
Pre-approval technical checks for imported CapCut final exports. **QA pass does not auto-approve**; human approval remains mandatory.

## Module
`app/pipeline/qa.py` — `analyze_export(path, expected={duration_s, aspect})`

## Checks (measured/best-effort)
- **ffprobe metadata:** duration, resolution, fps, codecs, size.
- **Video/audio stream presence:** vcodec/acodec.
- **Duration:** compares to expected clip window (warning if outside tolerance).
- **Aspect ratio:** compares to expected target (9:16/1:1/16:9) when provided.
- **Black frames:** ffmpeg `blackdetect` (segments/max duration).
- **Silence:** ffmpeg `silencedetect` (segments/max duration).
- **Loudness:** ffmpeg `volumedetect` (mean/max dB).
- **Decode check:** `ffmpeg -v error -i ... -f null -` passes.
- **Caption safe-area:** heuristic reminder only (not pixel-accurate subtitle layout detection).

## API
- `POST /api/exports/{export_id}/qa` (form `aspect=9:16|1:1|16:9`) — runs QA, saves `<export>.qa.json`, returns report.
- `GET /api/exports/{export_id}/qa` — returns saved report or NOT RUN.

## Report shape
`{ok, summary, checks[], measured{}, warnings[], errors[], path}`.

## Limitations
- No real-footage validation.
- Caption safe area is heuristic (no rendered subtitle bbox analysis).
- Loudness is simple mean/max (not LUFS).
- Black/silence detection thresholds are pragmatic defaults; may need tuning on real footage.
- Approval invalidation (fingerprint/hash/mtime) remains unchanged and still required.
