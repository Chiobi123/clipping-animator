# CapCut Handoff v2 (Milestone 4)

## Purpose
A self-contained, portable folder for manual CapCut Desktop finishing. No CapCut internal/project files are modified or generated.

## Package contents (`capcut_handoff/`)
- `clip_source.mp4` — preprocessed source clip
- `preview.mp4` — lightweight preview
- `subtitles.srt` — subtitle timing/text (Whisper timestamps when available)
- `subtitles.ass` — styled subtitle preset reference
- `metadata.json` — clip metadata, preset, targets, file list
- `edit_instructions.md` — human-readable CapCut steps
- `editing_recommendations.json` — structured timestamped recommendations
- `crop_recommendations.json` — heuristic crop/aspect guidance
- `audio_analysis.json` — measured ffmpeg audio signals + heuristics
- `thumbnail.jpg` — frame thumbnail

## How to use (manual)
1. Open CapCut Desktop, create project, import `clip_source.mp4` (or aspect render from clip folder).
2. Import/use `subtitles.srt` or reference `subtitles.ass`; style captions in CapCut.
3. Follow `edit_instructions.md` and `editing_recommendations.json` (opening/pacing/visual/ending/audio).
4. Apply crop per `crop_recommendations.json`; verify framing manually.
5. Export H.264 MP4 (recommended 9:16 1080x1920 for Shorts/Reels/TikTok).
6. Import final export into app Review & Approval; run QA check; approve explicitly.

## Safety/limits
- No undocumented CapCut draft JSON. No CapCut internal file edits.
- Original videos and approved exports never deleted.
- Recommendations are guidance (heuristic/measured), not auto-applied edits.
- Subtitle timing depends on transcript quality (real Whisper vs mock labeled).
