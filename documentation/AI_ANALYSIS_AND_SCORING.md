# AI Analysis and Scoring (Milestone 1)

## Inputs
- ffprobe metadata (duration/fps/resolution/codec)
- Faster-Whisper segments (word/segment timestamps) or labelled MOCK segments
- PySceneDetect scene boundaries (ContentDetector)

## Candidate generation
- Prefer scene windows; fall back to transcript-grouped windows; fall back to fixed windows.
- Windows normalized to min/max/target duration (MIN_CLIP_SECONDS, MAX_CLIP_SECONDS, TARGET_CLIP_SECONDS).

## Scoring (heuristic, deterministic)
- Base score 50.
- Length proximity to target duration bonus.
- Keyword bonus (tip/how/why/secret/best/important/key/mistake/learn/example/demo/intro/outro).
- Small early-hook bonus (<30s).
- Reason and source text stored per candidate.

## Metadata
- Ollama (local, optional) generates title/description/hashtags JSON; fallback template used if Ollama unavailable. meta.source records origin (ollama:<model> or template).

## Limitations (MVP)
- Heuristic scoring, not semantic highlight detection.
- No speaker/face/emotion model.
- No GPU acceleration.
- Whisper model not auto-downloaded (disk-safe); mock used when absent.


## Milestone 3 update
- Visual dimension now uses measured OpenCV signals when available (motion/brightness/black frames) plus scene overlap.
- Added transcript intelligence heuristics: Q&A pairing, repetition, topic-shift (lexical).
- Confidence is evidence-based (transcript real/mock, visual measured, semantic advisory) and separate from quality score.
- Ollama semantic hints: advisory only, bounded/validated, never overwrite measured signals.
- See `documentation/MULTIMODAL_INTELLIGENCE.md`.
