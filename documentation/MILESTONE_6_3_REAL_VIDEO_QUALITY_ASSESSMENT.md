# Milestone 6.3 — Real-Video Quality Assessment (Job #8)

Date: 2026-12-26 (read-only assessment, no rerun, no code/DB/config changes)
Job: #8 (done) | Video: #8
Source: `SubsPlease Dandadan - 01 (720p) 2ECB2F39.mkv` (user-uploaded, local)

## 1) Job status / performance

- Status: **done** (100%). Created/started: 2026-12-26T12:21:41Z. Finished: 2026-12-26T12:53:57Z.
- Total wall time: **~32 min 16 s** (23.95 min source).
- Stage timing (from log timestamps, UTC):
  - Probe+audio extract: 12:21:41Z–12:21:44Z (~3s)
  - Transcribe (Whisper): 12:21:44Z–12:39:02Z (~17m18s)
  - Scene detect: 12:39:02Z–12:43:16Z (~4m14s)
  - Visual analysis: 12:43:16Z–12:43:36Z (~20s)
  - Select + Ollama hint: 12:43:36Z–12:44:04Z (~28s, includes 1 Ollama call)
  - Render/handoff (8 clips): 12:44:04Z–12:53:57Z (~9m53s; per-clip ~38s–95s)
- Resource: python server PID 25796 active during run; sampled earlier ~131.7MB WS, 2561s CPU time (cumulative). No per-stage RAM profile recorded for this job (instrumentation existed in codebase but this was a normal pipeline run; harness metrics not used).
- Storage: 58.62GB free at job start (log) / ~57.9GB free after (observed). Above 30GB guard.

## 2) What worked (evidence)

- Upload + ingestion completed (711MB MKV accepted, ffprobe metadata stored: 1280x720, h264, 23.976fps, 1437.083s).
- Real FFmpeg probe/audio extraction/rendering worked on MKV.
- **Genuine Whisper transcription (not mock):** `model=base.en, is_mock=0, language=en, segments=216, words=1023, word timestamps present` (transcript JSON/DB).
- PySceneDetect ran: **50 scenes** detected.
- Visual analysis ran: 120 samples, motion 62.434, brightness 98.84, black_ratio 0.008.
- Clip selection produced 8 candidates (1 excluded as too_short). Handoff packages generated for all 8.
- All 8 clips rendered: `clip_source.mp4`, `preview.mp4`, `vertical_9x16.mp4`, `square_1x1.mp4`, `landscape_16x9.mp4` exist; ffprobe confirms video+audio streams.
- Handoff packages complete per clip (SRT/ASS/metadata/edit instructions/recommendations/crop/audio/thumbnail/source/preview).
- Ollama semantic hint was used (1 advisory call, bounded JSON adjustments).
- Pipeline completed with no errors.

## 3) What failed / critical quality issues

### A. Transcription content quality — CRITICAL
- Source audio is **Japanese anime**. `base.en` is an **English-only** Whisper model. It produced real model output, but the text is largely **garbled/hallucinated English**, not a faithful transcript of Japanese dialogue.
- Evidence (excerpt): "Aah! Come on! I'm gonna kill him! I'll kill him and kill him first! ..." / "I live here with the permission of the enemy from the community. I am the Gods of Death..." (nonsense in context).
- Large gaps with no segments: 0–90.28s, 224.6–284.6s (60s), 361.5–402.7s, 414.6–459.3s, 524.5–614.8s (90s), 727.8–790.9s, 835.6–967.8s (132s), 1020.4–1080.4s, etc. Only 216 segments/1023 words over 23.95 min — sparse and unreliable.
- **Impact:** downstream clip scoring/selection/subtitles are built on meaningless text.

### B. Clip selection quality — POOR (consequence of A + heuristics)
- Clips are not semantically meaningful highlights; they are windows around garbled speech.
- Some clips have repeated "I'm not afraid of you / I'm a loser" loops (clip 6) and repeated "kill him / she's dead" noise (clips 1/4) — signs of hallucinated/looping recognition.
- Hook/context/emotion labels are heuristic keyword hits on nonsense ("question", "Q&A structure detected", "emotion: inspiration/tension") — misleading.
- Clip 1 starts at 90.13s (first transcript region) but contains incoherent content; not a strong editorial hook.
- Only 1 exclusion recorded (too_short 1352.07-1354.21). No quality gate caught garbled-content clips.

### C. Subtitle quality — POOR
- Timestamps are **Whisper-derived (real model timestamps)**, not fabricated — but they align to garbled text.
- Formatting issues observed (clip 1 SRT): overlapping cues (28.05–28.35 overlaps 28.05–42.109), awkward splits ("I'm gonna" / "Kill him first!" as separate cues), very long cue (14s). Readability/segmentation needs work.
- `is_mock_transcript` is false (correct), but there is no "transcript quality unreliable / wrong-language audio" warning.

### D. Render/encoding observations
- Files exist and ffprobe-readable (video+audio present). Not manually played in this environment, but container/streams are valid.
- Duration mismatch (minor): source copy uses ffmpeg copy (`-c copy`) and can be slightly longer than requested window (e.g. clip1 source 46.977s vs target 46.92s; clip2 source 35.417s vs target 34.12s). Re-encoded aspect renders are closer (34.159s). Copy-mode keyframe snapping explains this.
- Aspect renders are center-padded/cropped (expected heuristic). No subject-aware reframing.

## 4) What is incomplete / not validated
- No human viewing of rendered clips in a player (ffprobe only).
- No CapCut import test with this real package.
- No subtitle burn-in/visual legibility check.
- No speaker/language identification. No Japanese/multilingual handling.
- No real memory-per-stage profile for this job.
- No QA run on exported finals (no final export/approval performed).

## 5) Genuine model vs heuristic (separation)

| Component | Genuine/model/measured | Heuristic/rule |
|---|---|---|
| Transcription | Faster-Whisper base.en real inference + word timestamps (model output) | "is_mock" flag logic; fallback path (not used) |
| Language | Whisper reported `en` | Wrong for this source (Japanese audio) — no language suitability check |
| Scene detection | PySceneDetect content detector (measured boundaries) | Fixed/default behavior |
| Visual | OpenCV sampled frame metrics (real measurements) | Activity/quality labels are thresholds |
| Audio (handoff) | ffmpeg volumedetect/silencedetect (measured) | "likely quiet/hot" labels heuristic |
| Semantic | Ollama llama3.2:3b returned 1 JSON hint (real local model call) | Hint is advisory only; small bounded score adjustments; no content understanding/grounding |
| Hook/story/emotion/context scoring | None (no semantic model) | Regex/keyword/lexical heuristics on transcript text |
| Clip boundaries | Segment timestamps (model) used as inputs | Windowing/snap/overlap rules |
| Crop/reframe | FFmpeg crop/pad (real render) | Center-crop heuristic only |
| Subtitles | Whisper timestamps | Cue chunking/formatting rules; overlap bug possible |

## 6) Recommended improvements (priority)

1. **P0 — Language/audio suitability gate:** detect source language/audio language (Whisper detect or ffprobe audio metadata) and **do not** run English-only model on non-English audio without warning; select multilingual model when available (policy decision; no auto-download). Mark transcript as unreliable/wrong-language.
2. **P0 — Transcript quality gate:** reject/flag low-confidence/garbled outputs (avg logprob/no_speech_prob/word density vs duration/gap ratio) before clip selection.
3. **P1 — Boundary/render accuracy:** use re-encoded cut for source (or keyframe-aligned copy) to avoid copy-mode duration drift; add post-render duration validation.
4. **P1 — Subtitle QC:** fix overlaps, cap cue duration/length, merge/split by punctuation+timing, validate SRT/ASS.
5. **P1 — Selection quality:** suppress clips with extreme repetition/hallucination signals; require minimum coherent speech density.
6. **P2 — Scoring honesty:** label scores as heuristic; downweight hook/emotion when transcript quality is poor.
7. **P2 — Performance:** per-stage metrics persisted per job (harness has it; pipeline job should too); consider chunking/progress for long transcribe.
8. **P3 — Reframe/subject awareness:** only after real transcript/clip quality is reliable.

## 7) Recommended next milestone
**M6.4 — Transcript/language quality gate + subtitle/render QC (no new models, no dashboard).** Fix the highest-impact real-world failure: wrong-language/garbled transcript feeding the whole pipeline. Add detection/flagging, subtitle overlap/timing fixes, and render duration consistency checks. Then revalidate with an English-speech short clip (not anime Japanese audio) to measure true clipping quality.

## Evidence references (local, not committed)
- Job/video/transcript rows: DB `app.db` (job 8, video 8, transcript 7)
- Transcript JSON: `C:\AI_VIDEO_CLIPPING_STORAGE\transcripts\video_8\transcript.json`
- Clips/handoffs: `C:\AI_VIDEO_CLIPPING_STORAGE\generated_clips\video_8\clip_01..08\`
- Server logs: `logs/server_m61.log` (upload 200) + DB job logs
