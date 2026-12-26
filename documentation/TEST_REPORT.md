# Test Report (Milestone 1)

Date: 2026-12-26
Environment: Windows 11 Pro, i5-7300U, 16GB RAM, no CUDA, C: 476GB total / ~26GB free at audit time (23-26GB during tests).

## Storage discovery (FIRST TASK - completed)
| Drive | Type | FS | Total | Free | Notes |
|---|---|---:|---:|---:|---|
| C:\ | Fixed (NTFS) | NTFS | 476.21 GB | ~26.1 GB (varied during tests) | Only drive detected. System disk. |

- **No secondary/external drive detected.** No drive with >=250 GB available.
- Real-video storage condition: **NOT SATISFIED** for confident multi-large-video processing.
- Action taken: default `MIN_FREE_GB_REAL=30` so real (non-synthetic) ingestion/processing is blocked; synthetic demo remains allowed. Storage root is configurable via `STORAGE_ROOT`.

## Tests executed (actual)

| # | Test | Result | Evidence |
|---|---|---|---|
| 1 | Application startup | PASS | `uvicorn app.main:app` started on 127.0.0.1:8765; `/api/system/health` returned 200 |
| 2 | Dashboard navigation | PASS (code served) | `/` serves frontend; tabs wired in JS (manual UI click not automated here) |
| 3 | Video ingestion (synthetic) | PASS | `POST /api/videos/synthetic` created video_id=1, job_id=1 |
| 4 | FFprobe metadata extraction | PASS | duration/width/height/fps/codec stored (24s, 1280x720, 25fps, h264) |
| 5 | Transcription (mock fallback) | PASS (MOCK, clearly labelled) | faster-whisper model not cached locally; pipeline logged "using MOCK transcript (no model download)"; transcript.is_mock=1, model=MOCK. **No real Whisper model downloaded.** |
| 6 | Scene detection | PASS (ran) | PySceneDetect executed; 0 scenes detected on synthetic color video (expected for uniform synthetic) |
| 7 | Clip candidate selection | PASS | 1 candidate generated (0-24s, score 84, reason transcript-aligned segment) |
| 8 | Clip scoring | PASS | deterministic score recorded |
| 9 | FFmpeg preprocessing | PASS | clip_source.mp4, preview.mp4, vertical_9x16.mp4, square_1x1.mp4, landscape_16x9.mp4 created |
| 10 | Subtitle generation | PASS | SRT generated (transcript.srt + per-clip subtitles.srt + handoff subtitles.srt) |
| 11 | Aspect-ratio outputs | PASS | 9:16, 1:1, 16:9 renders created |
| 12 | Preview playback | PASS (endpoint) | `/api/clips/1/preview` serves video file (HTTP endpoint verified by file presence; browser playback not automated) |
| 13 | CapCut handoff package generation | PASS | capcut_handoff/ contains edit_instructions.md, metadata.json, subtitles.srt |
| 14 | Final export import | PASS | `POST /api/clips/1/import-final` imported export_id=1, sha256 recorded |
| 15 | Approval and rejection | PASS | Approve returned ok; reject returned ok (recorded after invalidation demo) |
| 16 | Approval invalidation after file modification | PASS | Approved file modified; `/approval-status` auto-invalidated with reason "Approved file changed after approval" |
| 17 | Storage monitoring | PASS | `/api/system/storage` reports disk totals/free, drive list, block message |
| 18 | Processing cancellation | PASS | queued job (id=3) cancelled before start; status=cancelled |
| 19 | Error handling | PASS (observed) | storage-block message returned for real-job check; invalid/missing cases handled by API errors; Whisper missing-model fell back to MOCK with log |
| 20 | Application recovery after restart | PASS (code path) | startup calls `recover_stale_jobs()` marking running jobs failed. (Not force-killed mid-job in this run; logic present.) |

## Additional checks
- `/api/system/services`: ffmpeg ok, ollama reachable (200), n8n reachable (200). App works without them by design.
- Storage guard: real jobs blocked at <30GB free; synthetic allowed (verified).

## Mocked / not fully real
- **Transcription:** MOCK (faster-whisper installed but model not downloaded/cached; no download attempted). Real transcription requires model download and disk budget.
- **URL ingestion:** endpoint implemented (yt-dlp) but not executed against a real URL in this test.
- **Real-video processing:** intentionally blocked (storage condition not satisfied).
- **Browser UI clicks:** not automated; API/backend flows verified.
- **Recovery after restart:** handler exists; not simulated by killing mid-job.

## Known limitations
- CPU-only, one job at a time; long videos will be slow.
- No semantic/visual highlight model; heuristic scoring only.
- No CapCut draft generation/automation (by design).
- No publishing.
- C: disk low; no secondary drive.
