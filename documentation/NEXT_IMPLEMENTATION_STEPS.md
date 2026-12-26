# Next Implementation Steps (after audit approval)

## Manual actions required before building
1. **Free disk space / choose storage location.** C: has ~26 GB free. Video projects need much more. Decide: clean C: or point `storage/` to an external drive (junction/symlink) before real work.
2. **Confirm n8n reuse strategy.** n8n is already running at `127.0.0.1:5678` (separate project). Recommended: reuse it and add a dedicated workflow; do NOT deploy a second n8n.
3. **Confirm Whisper model budget.** First real transcription will download a model. On this CPU-only machine start with `small` (int8) or `base`.
4. **No secrets in repo.** When needed, create `configuration/.env` locally (already gitignored); never commit it.
5. **CapCut handoff choice (confirm):** default = safe handoff package (assets+SRT+edit instructions) for manual finish in CapCut. Experimental auto-draft generation only with explicit permission + backup + open-test.
6. **Social accounts:** do not connect until approval-gated publishing flow is built and you explicitly authorize each platform.

## Recommended next development milestone (Milestone 1 — local MVP, no publishing)

**Goal:** one local pipeline that takes a source video and produces CapCut-ready clip packages, then accepts the final CapCut export for human approval.

1. **Ingestion module** (`python/ingestion/`): accept local file path; validate with ffprobe; copy into `storage/originals/`; emit job manifest JSON.
2. **Transcription module** (`python/transcription/`): faster-whisper (CPU, int8, configurable) -> word-timestamp JSON + SRT in `storage/transcripts/`.
3. **Analysis + clip selection** (`python/analysis/`, `python/clip_selection/`): PySceneDetect scenes + transcript heuristics -> scored candidate windows (start/end/reason/score) in `storage/analysed/`.
4. **Pre-processing module** (`python/editing/`): FFmpeg trim/normalize/resize presets + SRT/ASS prep -> `storage/generated_clips/`.
5. **CapCut Handoff Package generator** (`python/editing/` or `python/publishing/handoff/`): per-candidate folder with trimmed clip, subtitles, `edit_instructions.md`, metadata.json, assets list. (CapCut = primary finishing editor.)
6. **Human review/approval gate**: record Approve/Reject/Request-changes for the **exact final CapCut-exported render** placed in `storage/approved/`. Any post-approval change invalidates approval. No publish action.
7. **n8n workflow**: orchestrate steps 1-6 (reuse existing n8n). 
8. **Tests**: unit tests for scoring/selection; integration test on a short royalty-free/local sample you provide. CapCut draft-generation test only if you explicitly approve the experiment.

## Milestone 2 (after Milestone 1 works)
- Metadata generation (titles/descriptions/hashtags) via local Ollama.
- Optional CapCut draft auto-generation experiment (backup + verified open test).
- Platform publishing adapters behind explicit approval + per-platform auth you control.

## Milestone 3 (only if justified)
- Redis queue + concurrent workers.
- SQLite/Postgres job store if JSON manifests become limiting.

## Hardware-aware limits
- CPU-only Whisper: use `tiny/base/small` int8; chunk long videos.
- No CUDA. 16 GB RAM: one heavy job at a time. 26 GB free disk: main risk.
