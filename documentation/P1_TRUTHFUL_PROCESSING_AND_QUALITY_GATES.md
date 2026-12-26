# P1 — Truthful Processing and Quality Gates

Date: 2026-12-26
Status: Implemented (local), tests passing

## Goal
Make processing honest and safe when transcription/audio quality is poor (wrong language, mock fallback, sparse/low-confidence output), and prevent misleading clip/subtitle output.

## Changes

### Transcription reliability (`app/pipeline/transcribe.py`)
- Added `_reliability()` heuristic assessment (no model downloads, no paid APIs).
- Metrics: segment count, word count, transcript coverage ratio, words/minute, max gap, gap count, avg word prob (when available).
- Flags unreliable when:
  - mock transcript used
  - very little speech for duration
  - low coverage / large untranscribed gaps
  - very low words-per-minute
  - low avg word confidence
  - English-only model (`*.en`) produces sparse low-coverage output on long audio (guard for wrong-language/non-English audio)
- Transcript result now includes `reliability` (status/is_reliable/warnings/metrics).
- Whisper segments now retain `avg_logprob` and `no_speech_prob` when provided.

### Pipeline gating (`app/services/pipeline.py`)
- Logs transcript reliability warnings.
- Marks unreliable transcript clearly in logs.
- Skips Ollama semantic hint when transcript is unreliable/mock.
- Passes `transcript_reliability` into candidate selection.
- Stores transcript reliability in pipeline result and in clip metadata.
- Adds render sanity check after source clip render (ffprobe duration/stream presence; warns on drift/missing stream).

### Candidate selection (`app/pipeline/intelligence/select.py`)
- Accepts `transcript_reliability`.
- When unreliable/mock: caps confidence/score, adds warning to weaknesses/explanation, marks `unreliable_transcript` quality flag.
- Does **not** exclude fallback candidates solely because transcript is unreliable (keeps visual/scene draft candidates).
- Result includes `transcript_unreliable` and `transcript_reliability`.

### Subtitles (`app/pipeline/subtitles.py`)
- Hardened cue split/flush to avoid bad overlap timing.
- Added stricter overlap/tiny-gap/long-cue normalization pass (second-pass overlap guard, max cue duration cap).

### Dashboard (`frontend/app.js`)
- Analysis view shows transcript warning for mock transcripts and points to clip reliability warnings.
- Clip detail shows transcript reliability warning block when `meta.transcript_reliability.is_reliable === false`.

### QA/export (`app/pipeline/qa.py`)
- Existing stream/duration/black/silence/loudness/decode checks retained (already present). No automatic approval.

## Safety/constraints respected
- No model downloads (`local_files_only` preserved).
- No paid APIs.
- No Docker/n8n/CapCut internals modified.
- No 30GB guard changes.
- No secrets committed.

## Tests
Passed:
- `python tests/test_intelligence_synthetic.py` (23 passed)
- `python tests/test_milestone3_multimodal.py` (29 passed)
- `python tests/test_milestone4_editing.py` (25 passed)
- `python tests/test_milestone6_harness.py` (6 passed)

## Known limits
- Reliability is heuristic (not a language-ID system). It prevents obvious bad cases (mock/sparse/gapped/low-confidence/English-only mismatch signals) but cannot guarantee semantic correctness.
- Existing already-generated clips (e.g., Job #8) are not retroactively rewritten; warnings apply to new runs and UI shows metadata when present.
- Dashboard is minimal warning surfacing (no redesign).
