# Milestone 6 — Validation Harness

## Purpose
Local-only validation/profiling for the existing pipeline. Measures real stage timings, resource usage (best-effort), and output quality signals before changing scoring/intelligence logic. **Not** a redesign and **not** a new AI engine.

## What it reuses (no duplication)
- Existing pipeline: `app/services/pipeline.py` (`run_pipeline`) and all existing engines (ffmpeg probe/extract/render, faster-whisper, PySceneDetect, OpenCV visual, heuristic scoring, Ollama advisory optional, subtitles, handoff, QA).
- Existing storage/DB/config/services.
- Added only: optional metrics timing instrumentation in `run_pipeline` (backward compatible) + harness/report/CLI.

## Files
- `app/services/pipeline.py` — small optional `metrics` timing hooks (no behavior change).
- `app/validation/harness.py` — validation runner + resource sampler + report writer.
- `app/validation/__init__.py`
- `scripts/run_validation.py` — CLI.
- `documentation/MILESTONE_6_VALIDATION_HARNESS.md`

## Safety / guards (preserved)
- **30GB minimum free-space guard preserved** (`MIN_FREE_GB_REAL=30`). Real-media run blocked when guard fails.
- Additional heuristic estimate check (source copy + estimated output). **No automatic deletion** to free space.
- No model downloads (`allow_download=False` unchanged). No CapCut internals changed. No Docker/n8n changes.
- Originals never modified. Previous validation runs never overwritten (unique run IDs).
- One heavy job at a time (runs synchronously). Local-only CLI; no public exposure.
- Harness distinguishes **synthetic** vs **real-media** runs in report.

## Run commands

### Synthetic validation (safe now)
```powershell
cd "C:\Users\pc\Desktop\PERSONAL PROJECTS ON WEB SEV AND AI AGENTIC ENGINEERING\clipping automator\AI_VIDEO_CLIPPING_SYSTEM"
python scripts/run_validation.py --synthetic --duration 24 --preference general --label "synthetic-smoke"
```

### Real-media validation (ONLY when ready)
Requires: >=30GB free on storage drive, explicit approval, user-provided local file. Do NOT use anime video until approved.

```powershell
python scripts/run_validation.py --source "C:\path\to\short_test_clip.mp4" --confirm-real --preference general --label "real-short-test"
```

## Report output
Written to: `C:\AI_VIDEO_CLIPPING_STORAGE\validation_runs\<run_id>\`
- `validation_report.json` — full structured report
- `validation_report.md` — human summary
- `stage_timings.json` — per-stage seconds
- `resource_usage.json` — peak RSS/VMS/CPU samples (best-effort)
- `pipeline_warnings.json` — warn/error logs
- `output_manifest.json` — generated files/paths/sizes

## Measurements
- **Video:** filename/size/duration/resolution/fps/codecs/aspect (ffprobe).
- **Transcription:** model, mock-vs-real, language, segment/word counts, word timestamps present, timestamp source label.
- **Scenes/visual:** scene count/bounds, OpenCV measured signals.
- **Audio:** per-clip ffmpeg volumedetect/silencedetect stored in handoff `audio_analysis.json` (referenced).
- **Clips:** count, timestamps, scores/confidence/weaknesses/explanations, handoff files, subtitle cue count.
- **Performance:** per-stage timings, total duration, peak RSS/VMS, CPU avg/max (if psutil available), temp/output storage.
- **Unavailable measurements** are reported as `null`/noted (not invented).

## Known limitations
- CPU%/RSS availability depends on psutil/Windows APIs; may be partial.
- Real-media quality still unproven until a real clip is run.
- Synthetic runs use mock transcript when Whisper model unavailable (labeled).
- No per-platform loudness (LUFS) / no semantic correctness scoring.
- Harness runs pipeline synchronously in-process (same as one-job constraint).

## Interpreting results
- Check `status`, `error`, `pipeline_warnings.json`.
- Confirm `transcription.is_mock` is false for real Whisper validation.
- Compare `stage_timings_s` to find bottlenecks.
- Review clip boundaries/explanations manually against the source.
- Use failures to drive M7+ fixes; do not retune scoring blindly before M6 evidence.