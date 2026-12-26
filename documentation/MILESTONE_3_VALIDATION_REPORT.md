# Milestone 3 Validation Report

## Constraints respected
- No real videos processed. No model downloads. No storage guard bypass (`MIN_FREE_GB_REAL=30` preserved; C: ~23GB free).
- Synthetic/controlled fixtures only. Existing Ollama/n8n reused. No duplicate services. No Docker changes.
- App bound to 127.0.0.1:8765.

## 1) Inspected
- Docs: `INTELLIGENT_CLIP_DISCOVERY.md`, `APPLICATION_ARCHITECTURE.md`, `PROCESSING_PIPELINE.md`, `AI_ANALYSIS_AND_SCORING.md`.
- Code: `app/pipeline/transcribe.py`, `analyze.py`, `visual.py` (new), `intelligence/{signals,scoring,select,config,ollama_semantic}.py`, `app/services/pipeline.py`, `app/db.py`, routers, frontend.
- Runtime: Ollama healthy at 127.0.0.1:11434 (`llama3.2:3b` present). Cached Whisper `base.en` present at `C:\Users\pc\.cache\huggingface\hub\models--Systran--faster-whisper-base.en` (~281.8MB).

## 2) Implemented
- Fixed real Faster-Whisper inference compatibility by downgrading `av` 19.1.0 -> 13.1.0 (av 19 broke faster-whisper `decode_audio` kwarg). No model download.
- Added `app/pipeline/visual.py` (OpenCV sampled-frame measured signals + simple heuristic labels).
- Wired visual analysis into pipeline/scoring/selection; added `analysis_coverage` and evidence-based confidence.
- Improved transcript intelligence heuristics: Q&A pairing, repetition detection, topic-shift heuristic, plus existing pause/silence/sentence completeness signals.
- Fixed Ollama semantic path: bounded prompt, JSON format, 120s timeout (CPU), 1 call/job max, advisory-only, fallback on error. Confirmed real response.
- Dashboard labels clarified: measured/heuristic/AI-interpreted/mock-unavailable; confidence labeled as evidence (not quality).
- Added Milestone 3 tests and docs.

## 3) Genuine Faster-Whisper inference (PASS)
- Model: `Systran/faster-whisper-base.en` (cached). `local_files_only=True`, CPU/int8.
- Fixture: `tests/fixtures/controlled_speech.wav` generated locally via Windows SAPI (David/Zira voices available) — controlled English speech, no download.
- Result (`tests/fixtures/whisper_base_en_result.json`):
  - language=en, probability=1.0
  - duration=20.292s
  - load=4.75s, transcribe=15.07s
  - 7 segments, 37 words, word timestamps present
  - Text matched source (all key phrases present): "Welcome to this test. How can you learn faster? The key is to practice every day. First, focus on one small skill. Second, get feedback quickly. This simple habit can change your results. Thank you for watching."
- Timestamps monotonic; segments aligned to sentence boundaries in this controlled case.
- Not a real-world video test; no noisy-audio WER benchmark.

## 4) Synthetic speech transcription accuracy
- Controlled fixture: PASS (near-exact text match, correct English detection, usable timestamps/word timestamps).
- Word error rate not formally computed with edit-distance library (not installed); manual/key-phrase validation passed.

## 5) Visual analysis (improved, basic/measured)
- PASS on synthetic ffmpeg test video (`testsrc`, 320x240, 2s): measured samples/motion/brightness/black-frame ratio/scene-change count returned.
- Real-world visual semantics not validated.

## 6) Ollama semantic analysis (PASS with caveats)
- Service/model health: PASS (`llama3.2:3b` available).
- Controlled case (`tests/fixtures/ollama_semantic_validation.json`): returned valid bounded JSON adjustments in 69.7s.
  - Input: question/advice excerpt.
  - Output: `{"hook_strength":8,"information_value":6,"emotional_value":9,"storytelling":7,"context_completeness":5,"standalone_value":4}` (conservative, plausible, advisory).
- Caveats: slow on CPU (~70-87s/call); only 1 controlled case stored as fixture; quality is plausible but not ground-truth. Pipeline limits to 1 call/job and falls back safely.

## 7) Multimodal evidence combination
- Transcript timestamps/text + scene detection + OpenCV visual measured signals + optional Ollama advisory hint.
- Visual affects visual-quality score/confidence evidence only.
- Semantic hint affects selected dimensions only (+/-10 cap).
- Coverage/confidence reported separately from quality score.

## 8) Confidence calculation
- Heuristic 0-100 (evidence confidence, not quality/engagement).
- Based on: real vs mock transcript, timestamps/segment presence, speech/coverage, visual measured availability, semantic advisory used, low-content/repetition penalties.
- Displayed with labels in dashboard.

## 9) What remains heuristic
- Hook/emotion/story/value scoring, Q&A/repetition/topic-shift detection, confidence, duplicate overlap/text-similarity, visual dynamic/dark labels.
- Visual "quality" is sampled-frame statistics, not semantic understanding.

## 10) Performance / memory observations
- Faster-Whisper base.en CPU/int8 on 20.3s controlled audio: load 4.75s, transcribe 15.07s. Memory not measured (psutil not installed).
- Ollama llama3.2:3b CPU: ~69-87s per bounded request (too slow for multiple calls) -> limited to 1/job.
- Visual sampling: cheap on 2s synthetic clip; frame-sampled (max 120 samples).
- One heavy job at a time preserved.

## 11) Tests run
- `python tests/test_intelligence_synthetic.py` => **23 passed, 0 failed**.
- `python tests/test_milestone3_multimodal.py` => **29 passed, 0 failed**.
- Manual/controlled checks: genuine Whisper inference PASS; Ollama semantic controlled case PASS (69.7s, valid JSON).
- Existing synthetic E2E pipeline previously passed (Milestone 2); server restarted and `/api/system/health` returned ok.

## 12) Remaining limitations
- No real videos processed/validated.
- No diarization; no true semantic NLU; no object/face/emotion model.
- Ollama slow on this CPU; semantic evidence limited.
- No WER library metric.

## 13) Existing functionality preserved
- Storage guard, CLIP_STORAGE_ROOT, DB migrations additive, CapCut handoff/approval flow, dashboard, synthetic pipeline path all intact. No Docker/n8n/Ollama config changes.
