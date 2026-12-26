# P2 — Intelligent Clipping Engine (Increment)

Date: 2026-12-26

## What exists (reused)
- Transcript/scene/visual/audio signal extraction (Faster-Whisper, PySceneDetect, OpenCV, ffmpeg).
- Heuristic multi-dimension scoring (`hook/info/emotion/story/context/speech/visual/ending/standalone`) with preference weights.
- Boundary snapping to transcript segments, dedupe by text similarity + overlap, excluded-candidate logging.
- Optional bounded Ollama advisory hint (local, not required).

## P2 changes in this pass
- Integrated transcript reliability into selection: unreliable/mock transcripts cap confidence/score and add explicit warnings; they no longer produce "confident" misleading picks.
- Preserved fallback candidate generation when transcript is unreliable (visual/scene draft still possible) instead of dropping everything.
- Kept scoring transparent as heuristic/AI-assisted (not semantic truth).

## Still limited (honest)
- No true semantic understanding, speaker diarization, or narrative model.
- Hook/story/emotion are lexical/heuristic cues.
- No subject-aware reframing.
- Real clip quality still depends on transcript quality and needs supported-language real validation (P4).
