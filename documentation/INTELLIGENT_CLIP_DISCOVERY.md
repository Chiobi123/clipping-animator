# Intelligent Clip Discovery (Milestone 2)

## Goal
Find worthwhile clip moments (hooks, insight, story, emotion, clear endings) — not arbitrary fixed cuts. Scores are heuristic/AI-assisted guidance, not virality truth.

## What was inspected (before changes)
- app/pipeline/analyze.py (scene detect + simple window/keyword scoring)
- app/pipeline/transcribe.py (faster-whisper CPU/int8, local_files_only; MOCK fallback)
- app/pipeline/metadata.py (Ollama optional metadata + template fallback)
- app/services/pipeline.py (orchestration)
- app/config.py, app/db.py, routers, frontend
- DB: clips table had score/reason/meta_json only; no dimension breakdown.

## New modules
- app/pipeline/intelligence/config.py — weights + preference profiles (educational/motivational/entertainment/storytelling/podcast/interview/documentary/business/general)
- app/pipeline/intelligence/signals.py — transcript/structure signals (hooks, emotion cues, sentence completeness, silence/coverage, speech stats)
- app/pipeline/intelligence/scoring.py — 9-dimension scoring, confidence, weaknesses, explanation
- app/pipeline/intelligence/select.py — transcript-aware candidate generation, snapping to segments, safeguards, text-similarity dedupe, overlap dedupe, ranking
- app/pipeline/intelligence/ollama_semantic.py — optional bounded Ollama semantic hints (health check, timeout, fallback)

## Candidate generation (transcript-aware)
- Builds windows from transcript segments (preferred), else scenes, else fixed windows.
- Snaps boundaries to segment start/end; pads small margins.
- Extends forward when ending looks incomplete and next segment is close.
- Drops leading partial segment when it starts mid-sentence.
- Enforces min/max/target duration (configurable). Long windows split.

## Scoring dimensions (0-100 each, weighted to overall 0-100)
1. Hook strength (question/claim/surprise/advice cues, early position)
2. Information value (explanation/lesson/example cues, word density)
3. Emotional value (text-inferred emotion cues; labeled as inferred)
4. Storytelling (narrative cues, completeness)
5. Context completeness (mid-sentence start, incomplete end, silence/coverage)
6. Speech quality (measured: words/sec, pauses, segment count)
7. Visual quality (limited: scene overlap/changes heuristic)
8. Ending quality (sentence-complete, takeaway cues, trailing silence)
9. Standalone value (derived from context/info/hook/length)

Weights are configurable by preference profile (normalized to 100). Every candidate stores overall score, dimension scores, weights, explanation, confidence, hook type, transcript excerpt, weaknesses, measured signals.

## Hook/moment detection
- Heuristic keyword/pattern cues: question, surprising, strong_claim, advice, story, list, insight; emotion cues: excitement/humor/tension/inspiration.
- Optional Ollama semantic hints: only if Ollama healthy and model present; bounded excerpt (<=800 chars), timeout 15s, JSON-only small adjustments (-10..10) for select dimensions; failures ignored.
- Clearly separated: measured signals (timing/word counts/coverage), heuristic classifications (patterns), AI interpretations (Ollama hints, advisory).

## Poor-clip safeguards
- Excludes: too short, duplicate text (SequenceMatcher >0.90), overlap duplicate (>72% overlap, lower score removed), low-quality (very low speech/mostly silence/low context/low standalone when transcript exists).
- Flags weaknesses: mid-sentence start, abrupt/incomplete end, leading/trailing silence, long pauses, low transcript content, too short/long.
- Exclusions logged with reason.

## Ranking
- Score desc, then time. Overlap dedupe keeps stronger candidate. Text dedupe removes near-identical. Top 8 kept. Preference affects weights (not separate pipeline).

## Dashboard improvements
- Clips show score, confidence, hook type, preference, explanation snippet.
- Clip detail shows dimension breakdown+weights, explanation, transcript excerpt, weaknesses, measured signals, handoff/approval.
- Filter/sort: highest score, hook strength, information value, storytelling, duration, newest; min score; preference.
- Regenerate candidates button (queues new job with preference). Existing dark design preserved.

## Testing (synthetic fixtures, no real audio/video)
Script: `tests/test_intelligence_synthetic.py` — 23 passed, 0 failed.
Covered: strong educational explanation, Q&A, story, surprising statement, long pause, incomplete sentence, overlapping candidates, repeated statements, weak opening/strong ending, missing-context/mid-sentence, preference weight differences, no-transcript fallback.
Also ran real synthetic pipeline end-to-end (ffmpeg + PySceneDetect + MOCK transcript) after changes: PASS (job completed, clip stored with new fields).

## What still uses heuristics
- All dimension scoring, hook/emotion detection, context completeness, duplicate detection, confidence.
- Visual quality is limited (scene-overlap heuristic only).

## What genuinely uses Ollama (optional)
- Metadata generation (existing) — optional, template fallback.
- Semantic hint adjustments — optional, bounded, health-checked; skipped when Ollama unavailable or transcript is mock. Not required.

## Untested without real videos
- Real Whisper transcription quality/boundaries on speech.
- Real scene/visual quality on non-synthetic footage.
- Real Ollama semantic hint usefulness on real transcripts.
- Long-video performance and disk pressure.

## Safety preserved
- 30 GB real-video guard intact. No model downloads. No real-video processing. One heavy job at a time. No Docker/CapCut internals modified. App local 127.0.0.1.
