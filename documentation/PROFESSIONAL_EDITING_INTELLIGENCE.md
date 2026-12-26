# Professional Editing Intelligence (Milestone 4)

## Scope / honesty
Local, CPU-only, synthetic-tested preparation layer. No real videos processed. No CapCut internals modified. Recommendations are heuristic/measured guidance; no automatic creative edits are applied silently.

## Subtitle engine (`app/pipeline/subtitles.py`)
- **Timing source:** Whisper segment timestamps and word timestamps when available (`transcribe.py` now preserves `words[]` with start/end/prob). Mock transcripts include approximate word timings (labeled mock).
- **Grouping:** word-based cue builder (`build_cues`) with configurable `max_words`, `max_lines`, `max_chars`, min/max duration; sentence-boundary flush; overlap/tiny-gap fix.
- **Outputs:** `subtitles.srt` and `subtitles.ass` (styled preset).
- **Presets:** clean, podcast, educational, bold_social, minimal, cinematic. Recommended by clipping preference (`recommend_preset`).
- **Limits:** not a broadcast-grade captioner; no speaker diarization; styling is recommendation (CapCut styling may differ).

## Editing recommendation engine (`app/pipeline/editing.py`)
Per clip, generates structured recommendations (`editing_recommendations.json`) with timestamp/range, recommendation, reason, confidence, mode (manual/automatic label; currently guidance/manual).
Covers:
- **Opening:** tighten hook, remove pre-roll pause, optional intro caption.
- **Pacing:** trim silence (uses measured silencedetect), avoid mid-sentence cuts, jump-cut caution for long clips.
- **Visual:** scene-change alignment, motion-aware zoom caution, B-roll suggestion only when profile fits.
- **Ending:** complete sentence/takeaway, trim trailing silence.
- **Engagement/audio:** keyword highlight, title/hook for some profiles, loudness/peak/music guidance.

Profiles influence defaults (not separate pipelines): podcast/educational/motivational/documentary/interview/business/entertainment/storytelling/general.

## Crop/reframe recommendations (`recommend_crop`)
- Heuristic only (no face/speaker tracking, no downloaded CV models).
- Uses source dimensions + measured visual signals (motion/black ratio/orientation).
- Outputs 9:16/1:1/16:9 recommendation + confidence + manual CapCut adjustment note.
- Center-crop default for landscape; conservative notes when motion/high uncertainty.

## Audio analysis (`analyze_audio`)
Measured via FFmpeg (best-effort):
- `volumedetect`: mean/max volume dB.
- `silencedetect`: silence intervals/longest silence.
Heuristics derived: likely quiet/loud, may clip/hot, has long silence. No copyrighted music added/downloaded.

## Dashboard
Clip detail loads handoff v2 summary (subtitle preset/cues, crop, audio, recommendation sample, instructions preview) and provides QA action for imported exports.

## Tests (synthetic)
`tests/test_milestone4_editing.py` — 25 passed: cue grouping/timing, SRT/ASS generation, presets, crop heuristics, audio analysis structure, recommendations schema, handoff package completeness, QA report/failure handling.

## Untested / limitations
- No real-footage validation (framing, caption readability on real video, noisy speech).
- No face/speaker tracking; no object/scene semantic understanding.
- No automatic CapCut edits; no draft JSON.
- Audio "quality" is limited to ffmpeg signal measurements + heuristics.
