# Multimodal Intelligence (Milestone 3)

## Scope / honesty
This milestone improves and validates the local intelligence components using **synthetic/controlled fixtures only** (no real videos, no model downloads). Scores/confidence are heuristic/AI-assisted guidance, not virality truth.

## 1. Transcript intelligence (Faster-Whisper + heuristics)
**Genuine inference (validated):** Faster-Whisper `base.en` (cached at `C:\Users\pc\.cache\huggingface\hub\models--Systran--faster-whisper-base.en`, ~281.8MB) loaded with `local_files_only=True`, `device=cpu`, `compute_type=int8`. Controlled SAPI English WAV (`tests/fixtures/controlled_speech.wav`) transcribed successfully.
- Result: `tests/fixtures/whisper_base_en_result.json`
- Language: en (prob 1.0), duration 20.292s, load 4.75s, transcribe 15.07s, 7 segments, 37 words.
- Word timestamps present (`word_timestamps=True`).
- Output matched source text closely (all key phrases present; timestamps monotonic). No real-world/video noise validation.

**Transcript signals (heuristic, from real timestamps/text):**
- sentence completeness / starts-mid-sentence / ends-incomplete
- long pauses (gap > 1.2s), leading/trailing silence, transcript coverage
- words/sec, segment count
- hook cues (question/surprising/claim/advice/story/list/insight) — lexical patterns
- Q&A pairing heuristic (question followed by answer-like segment)
- repetition heuristic (lexical repeat ratio / repeated bigrams)
- topic-shift heuristic (low lexical overlap between halves)
- emotion cues (text-inferred only)

**Not implemented / not claimed:** speaker diarization, true semantic understanding from keywords alone, ASR WER on real videos.

## 2. Visual analysis (OpenCV, measured sampled frames)
Module: `app/pipeline/visual.py` (`analyze_visual`, sampled every 1s, max 120 samples).
**Measured:** samples, duration, width/height/aspect/orientation, avg brightness, avg motion (frame-diff mean), motion variance, black-frame ratio, scene-change count/rate.
**Heuristic labels (from thresholds):** activity level, dark, has_black_frames, visually_dynamic, portrait_suitable_for_shorts.
**Not claimed:** emotion recognition, face/object understanding, aesthetic quality. No model downloads.

## 3. Scene detection
PySceneDetect ContentDetector (`app/pipeline/analyze.py`) remains; used as scene boundary/overlap signal. On synthetic solid-color videos it may return few/no scenes (expected).

## 4. Ollama semantic analysis (optional, advisory)
Module: `app/pipeline/intelligence/ollama_semantic.py`.
- Health check via `/api/tags`; model presence checked.
- Bounded input (<=600 chars excerpt), bounded output (`num_predict=80`, JSON format), timeout (120s), JSON parse/validation, conservative -10..10 integer adjustments.
- **Advisory only**: small adjustments to selected dimensions; never overwrites measured signals; never required.
- Fallback: returns `None` on unavailable/timeout/parse error; pipeline continues.
- **Performance:** on this CPU-only machine (i5-7300U) `llama3.2:3b` took ~70-87s for one bounded request. Pipeline limited to **1 semantic call per job** and skips mock transcripts.

## 5. Multimodal fusion
`app/services/pipeline.py` combines:
- transcript segments + timestamps (Faster-Whisper or mock)
- scene boundaries (PySceneDetect)
- visual measured signals (OpenCV)
- optional Ollama semantic hint (advisory)
into candidate generation/scoring (`app/pipeline/intelligence/*`).

Fusion rules (simple/transparent):
- visual measured signals influence only the visual-quality dimension (and confidence evidence)
- semantic hint can adjust only selected dimensions by +/-10 max
- transcript/speech/structure signals drive most dimensions
- no invented cross-modal "understanding"; explanation states what was measured vs unavailable

## 6. Confidence / coverage (separate from clip quality)
Per candidate (`scoring.py`):
- `overall_score`: weighted heuristic quality score (0-100)
- `confidence`: heuristic evidence confidence (0-100), not quality and not engagement prediction
- `analysis_coverage`: transcript real/mock/none, timestamps present, visual measured/unavailable, semantic advisory/none

Confidence increases with: real transcript+timestamps, speech/coverage, visual measured, semantic advisory used. Decreases with: mock/no transcript, low words, repetition.

## 7. Testing methodology
- `tests/test_intelligence_synthetic.py` (23 pass): heuristic scoring/ranking/boundary/dedupe logic on synthetic transcript fixtures.
- `tests/test_milestone3_multimodal.py` (29 pass): validates genuine Whisper artifact, visual analysis on ffmpeg-generated synthetic video, Ollama unavailable/fallback behavior, multimodal coverage/confidence/ranking, mock-vs-real confidence.
- `tests/fixtures/whisper_base_en_result.json`: genuine Whisper inference artifact (controlled SAPI speech).
- `tests/fixtures/ollama_semantic_validation.json`: one controlled Ollama semantic case (real local model, bounded JSON).

## 8. Known limitations
- No real-video validation (blocked by disk guard; synthetic only).
- ASR quality on real noisy video untested.
- Visual analysis is basic sampled frame statistics (no content semantics).
- Emotion/virality/object/face claims are not supported.
- Ollama semantic quality is advisory and slow on CPU; only 1 controlled case recorded in fixture + manual checks.
- No speaker diarization.
- Scene detection may be limited on synthetic/uniform videos.
