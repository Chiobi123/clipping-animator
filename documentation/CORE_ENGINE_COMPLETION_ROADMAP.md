# Core Engine Completion Roadmap

Date: 2026-12-26
Scope: core pipeline engines only (no dashboard redesign). Based on code inspection of `app/` + tests + docs on `main`.

## Goal workflow (target)
Long video -> Ingestion -> Transcription -> Scene analysis -> Multimodal understanding -> Content intelligence -> Clip discovery -> Ranking -> Clip selection -> Editing preparation -> CapCut handoff -> Export QA -> Human approval.

## Current reality (summary)
- The pipeline runs end-to-end on **synthetic/short controlled inputs** with FFmpeg + Faster-Whisper (local, cached) + PySceneDetect/OpenCV + heuristic scoring + optional Ollama advisory hint. CPU-only, one heavy job.
- **Not proven on real long-form footage** (explicitly blocked by policy/disk). Many "intelligence" signals are heuristic or measured-simple (not semantic/visual understanding).
- Tests: 77 passing synthetic/unit-style tests (`test_intelligence_synthetic.py`, `test_milestone3_multimodal.py`, `test_milestone4_editing.py`). No real-media integration/E2E/perf tests.

## Engine status (inspected)

| # | Engine | Status | Evidence (code) | What is real vs heuristic |
|---|---|---|---|---|
| 1 | Video ingestion & validation | **Partial** | `routers/videos.py`, `services/storage.py`, `pipeline/ffmpeg.py` | Real: upload/local/URL/synthetic, ffprobe validation, copy into storage, 30GB guard. Gaps: weak MIME/ext/size limits, URL ingest trusts yt-dlp output path handling loosely, no duplicate-hash detection, no resumable/chunked upload, no long-video preflight (duration/codec/bitrate). |
| 2 | Video/audio extraction | **Partial** | `ffmpeg.extract_audio/make_preview/cut_clip` | Real FFmpeg extract (16k mono wav), preview, aspect renders. Gaps: no loudness-normalized analysis track, no stream selection for multi-audio, no error classification, no progress/timeout tuning per duration. |
| 3 | Speech transcription | **Partial** | `pipeline/transcribe.py` | Real: faster-whisper local model (`local_files_only`, no download), word timestamps, SRT/JSON. Fallback: deterministic MOCK transcript when model unavailable. Gaps: no real-speech validation, no VAD tuning, no chunking for long videos, no language detection policy, no confidence/quality metrics surfaced, mock can mask failures. |
| 4 | Word-level timestamps | **Partial** | `transcribe.py` word loop; `subtitles.py` uses words | Real when Whisper returns words. Gaps: not validated on real footage; no alignment confidence filter; fallback evenly splits words (fake timing). |
| 5 | Scene detection | **Partial** | `analyze.py` -> PySceneDetect ContentDetector | Real scene boundaries (content detector). Gaps: no adaptive threshold, no shot classification, no fallback metrics, empty on failure; no transcript+scene fusion beyond overlap count. |
| 6 | Visual analysis | **Heuristic / limited** | `pipeline/visual.py` (OpenCV sampling) | Measured: brightness/motion/black ratio/scene-change count from sampled frames. Heuristic labels only. Missing: subject/face detection, saliency, reframing map, motion tracking, thumbnail quality scoring. |
| 7 | Audio analysis | **Heuristic / limited** | `pipeline/editing.py:analyze_audio` | Measured via ffmpeg volumedetect/silencedetect (mean/max volume, silence intervals). Heuristic labels (quiet/hot/long silence). Missing: LUFS, noise/SNR, speech/music ratio, clipping detection detail, filler-word/silence alignment to transcript. |
| 8 | AI semantic understanding | **Heuristic / limited (optional advisory)** | `intelligence/ollama_semantic.py`, `pipeline/metadata.py` | Real optional local Ollama call: 1 advisory hint/job (bounded JSON adjustments) + metadata generation fallback templates. Not semantic understanding: no grounding, no claim verification, no topic model, no summary quality checks. Must remain labeled advisory. |
| 9 | Content classification | **Heuristic / limited** | `intelligence/config.py` preference profiles | Preference weights only (educational/motivational/etc.). Not classification from content; user-selected profile. Missing: actual content-type detection. |
| 10 | Hook detection | **Heuristic / limited** | `intelligence/signals.py` regex cues | Regex keyword/question patterns. No semantic hook detection, no audio/visual hook signals. |
| 11 | Storytelling & context understanding | **Heuristic / limited** | `signals.py`, `scoring.py` | Lexical cues (story words, Q&A, repetition, topic-shift by token overlap). No discourse model, no entity/coref, no narrative arc detection. |
| 12 | Intelligent clip discovery | **Partial** | `intelligence/select.py` windowing+snap | Real candidate generation from transcript segments/scenes + boundary snapping. Gaps: weak on noisy/no-transcript cases, no speaker turns, no chapter/topic segmentation, limited to 8 clips. |
| 13 | Clip scoring & ranking | **Partial** | `intelligence/scoring.py` | Deterministic weighted multi-dimension score + confidence/coverage labels. Gaps: not calibrated on real clips, weights hand-tuned, confidence is heuristic, can over-reward keyword cues. |
| 14 | Clip boundary selection | **Partial** | `select._snap_to_segments` | Snaps to segment bounds, extends for incomplete endings, trims leading mid-sentence. Gaps: no forced alignment, no silence snap, no scene-boundary priority, can still cut awkwardly on real speech. |
| 15 | Duplicate detection | **Partial** | `select.py` SequenceMatcher + overlap ratio | Lexical text similarity + time overlap. Gaps: semantic duplicates missed, near-duplicate different wording not caught, no cross-job dedupe. |
| 16 | Subtitle generation | **Partial** | `pipeline/subtitles.py` | Real SRT/ASS generation, cue chunking, presets by preference. Gaps: no burn-in option, no readability QC, no caption safe-area render validation, fallback timing fabricated when no word timestamps. |
| 17 | Editing recommendations | **Partial** | `pipeline/editing.py` | Heuristic/manual recommendations + measured audio/visual refs. Correctly non-automated. Gaps: recommendations not validated against real edits, no per-platform presets beyond aspect list, no music/licensing workflow. |
| 18 | Aspect-ratio & reframing intelligence | **Heuristic / limited** | `ffmpeg.cut_clip` pad/crop; `editing.recommend_crop` | Real FFmpeg center pad/crop renders. Reframe is center-crop heuristic only (no subject tracking). Missing: face/subject-aware crop (would need model; CPU cost). |
| 19 | CapCut handoff | **Implemented but insufficiently validated** | `pipeline/handoff.py` | Real package: clip_source/preview/SRT/ASS/metadata/edit instructions/recommendations/crop/audio/thumbnail. Gaps: no real-user CapCut import validation, no schema versioning/migration, no package integrity manifest/checksum file. |
| 20 | Export quality assurance | **Partial** | `pipeline/qa.py`, approvals QA endpoints | Real ffprobe+ffmpeg checks (streams/duration/aspect/black/silence/volume/decode). Gaps: thresholds coarse, no per-platform profile, no subtitle legibility/safe-area render check, no loudness target (LUFS), no file corruption beyond decode. |
| 21 | Human review & approval | **Partial** | `routers/approvals.py`, DB approvals/exports | Real import/export record, approve/reject, hash+mtime fingerprint invalidation. Gaps: `import-final-path` accepts arbitrary local path (should be constrained), no reviewer identity/audit user, no "re-approve after QA pass" policy enforcement, no publish gating beyond status. |

## Key weaknesses (priority)
1. **No real-footage validation** - biggest unknown; synthetic tests pass but do not prove transcription/scene/selection quality.
2. **Transcription robustness** - long-video chunking, VAD/quality handling, model-missing behavior, and real word timestamps unproven.
3. **Boundary quality** - snap logic is simple; real speech will expose bad cuts/silence/overlap.
4. **Semantic/visual "intelligence" is mostly heuristic** - correct as labeled, but limits clip quality; must not be marketed as understanding.
5. **Reframe is center-crop only** - risky for landscape->9:16 real subjects.
6. **QA thresholds are coarse** - can pass bad exports or warn noisily.
7. **Security/consistency gaps** - `import-final-path` path trust; no package manifest/checksums.
8. **No performance profile** - CPU/RAM/time unknown for 30-120 min real videos.

## Roadmap (sequential, CPU-friendly)

### M6 — Real-media validation harness (no new models)
- **Why:** prove/fail engines on real footage before adding features.
- **Improve:** add fixture-based integration test runner for a *user-provided local short clip* (not committed); capture metrics (time, RAM peak, transcript segments, clip counts, QA result); add golden JSON assertions for deterministic stages.
- **Reuse:** existing pipeline/services, pytest, ffmpeg/ffprobe.
- **New:** `tests/integration_real/` (local-only, skipped unless env path set), `scripts/profile_job.py`.
- **Tests:** integration test (skipped by default), perf smoke.
- **Done when:** one real short clip runs end-to-end locally with recorded metrics; failures categorized.
- **Resources:** CPU only, existing model cache, needs disk space >30GB and user-provided clip.

### M7 — Transcription & boundary hardening
- **Why:** clip quality depends on accurate transcript/timestamps and clean cuts.
- **Improve:** long-audio chunking, VAD option, transcript quality signals (avg word prob, no-speech ratio), silence-aware boundary snap, minimum-hook lead-in, configurable segment merge.
- **Reuse:** faster-whisper, ffmpeg silencedetect, existing snap/select.
- **New:** `pipeline/transcribe.py` chunking/metrics; `intelligence/select.py` silence+scene-aware snap.
- **Tests:** synthetic long-audio chunk tests, boundary cases, no-speech/low-confidence cases.
- **Done when:** no mid-sentence cuts in test corpus; long input doesn't OOM/crash; mock clearly labeled.

### M8 — Clip scoring calibration & explainability
- **Why:** ranking is heuristic and uncalibrated.
- **Improve:** normalize scores per-video, add score calibration fixtures, expose "measured vs inferred" in metadata/UI payloads, tune duplicate/topic-shift thresholds with tests.
- **Reuse:** scoring/signals/config.
- **New:** calibration fixture set, score snapshot tests.
- **Tests:** deterministic ranking snapshots, duplicate/overlap regressions.
- **Done when:** stable ranking on fixtures; explanations reference measured signals.

### M9 — Reframing & subtitle QC (CPU-safe)
- **Why:** center crop risky; subtitles need QA.
- **Improve:** smarter center-crop heuristics (motion-weighted crop window from sampled frames), subtitle readability/language checks, caption safe-area metadata, optional burn-in preview (ffmpeg) behind flag.
- **Reuse:** OpenCV sampling, ffmpeg, subtitle builder.
- **New:** `pipeline/reframe.py` (heuristic), subtitle QC report.
- **Tests:** aspect crop math, subtitle length/overlap/timing tests.
- **Done when:** 9:16 output keeps motion centroid better than center-only on fixtures; subtitles pass QC rules.

### M10 — Export QA + approval hardening
- **Why:** prevent bad/unsafe finals.
- **Improve:** QA profiles (9:16/1:1/16:9), loudness/black/silence thresholds configurable, require QA pass/warn acknowledgement before approval (policy in API), constrain `import-final-path` to allowed roots, add handoff manifest checksums.
- **Reuse:** qa.py, approvals router, storage allowed_roots.
- **New:** QA policy gate, manifest.json.
- **Tests:** QA threshold tests, approval invalidation/path traversal tests.
- **Done when:** cannot approve missing/changed/failing-hard-QA export; path import constrained.

### M11 — Performance & reliability
- **Why:** real long videos are heavy on CPU/RAM/disk.
- **Improve:** stage timings/metrics in job result, temp-file cleanup, resumable/retry per stage (idempotent artifacts), ffmpeg timeout scaling, disk preflight by estimated output size.
- **Reuse:** jobs DB, storage, pipeline.
- **New:** job metrics table/JSON, cleanup routine.
- **Tests:** cancellation/cleanup/restart recovery tests.
- **Done when:** 60-min test input (synthetic or real local) completes within acceptable CPU/RAM; restart recovery clean.

## Dependencies / order
M6 first (truth) -> M7/M8 (quality) -> M9 (output) -> M10 (safety) -> M11 (scale). Do not start M9+ before M6 reveals real failures.

## Hardware/storage constraints (must keep)
- CPU-only, 16GB RAM, one heavy job at a time. Whisper `int8` on CPU.
- 30GB free-disk guard for real jobs unchanged; synthetic allowed.
- No model downloads. No real footage processing until disk/SSD ready and user approves.
- Local-only backend; no Docker/n8n/CapCut internal changes.
