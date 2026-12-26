# Processing Pipeline (Milestone 1)

## Flow
1. Ingest: upload / local path / URL (yt-dlp) / synthetic test video. Validated by ffprobe, copied into storage/originals/. Originals never modified.
2. Probe: ffprobe metadata (duration/resolution/fps/codec).
3. Audio extract: FFmpeg -> 16kHz mono WAV (temp).
4. Transcribe: Faster-Whisper (CPU, int8, local_files_only by default to avoid surprise downloads). If model unavailable, a clearly labelled MOCK transcript is generated (pipeline continues).
5. Scene detect: PySceneDetect ContentDetector.
6. Clip selection: scene/transcript-window candidates scored by length/keyword/hook heuristics; top candidates kept.
7. Pre-process (FFmpeg): per-candidate source clip + preview + aspect renders (9:16, 1:1, 16:9) + per-clip SRT.
8. Metadata: Ollama local model if reachable, else template fallback (labelled by source).
9. CapCut handoff package: capcut_handoff/ with subtitles.srt, edit_instructions.md, metadata.json (+ clip source).
10. Human review: preview in dashboard; user finishes in CapCut Desktop.
11. Final import: user imports final CapCut export.
12. Approval gate: approve/reject recorded; approval bound to exact file fingerprint (sha256+size+mtime). Post-approval change auto-invalidates.

## Resource rules
- One heavy job at a time.
- No Whisper+Ollama+heavy FFmpeg overlap by design (sequential stages).
- Real jobs blocked when free disk < MIN_FREE_GB_REAL (default 30 GB). Synthetic demo allowed.
- Temp audio cleaned after job.

## Cancellation / recovery
- Queued job: cancelled immediately.
- Running job: cancel requested; pipeline checks between stages/renders.
- Stale running jobs marked failed on app restart.


## Milestone 3 update
- Added `app/pipeline/visual.py` (OpenCV sampled-frame measured signals: motion/brightness/black ratio/scene-change count).
- Pipeline now runs visual analysis after scene detection and passes visual+semantic evidence into candidate scoring.
- Ollama semantic hint is optional/advisory (1 bounded call/job, 120s timeout, JSON-validated, skipped on mock/unavailable).
- See `documentation/MULTIMODAL_INTELLIGENCE.md` and `documentation/MILESTONE_3_VALIDATION_REPORT.md`.

## Milestone 4 update
- After clip render: build subtitle cues (Whisper word timestamps when available) -> SRT+ASS presets.
- Generate audio analysis (ffmpeg volumedetect/silencedetect), crop heuristic, editing recommendations.
- Handoff v2 package written per clip. QA endpoint available for imported final exports.
