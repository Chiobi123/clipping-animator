# User Guide (Milestone 1)

## Start
    cd "C:\Users\pc\Desktop\PERSONAL PROJECTS ON WEB SEV AND AI AGENTIC ENGINEERING\clipping automator\AI_VIDEO_CLIPPING_SYSTEM"
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8765

Open http://127.0.0.1:8765

## Safe demo (no real video)
1. Open Upload / URL -> click "Generate synthetic & process".
2. Watch progress in Processing queue.
3. View Analysis results and Generated clips.
4. Open clip details, copy CapCut handoff folder path.
5. Finish in CapCut Desktop (manual) and export final render.
6. In Review & approval, import final render, then Approve/Reject.
7. Re-check status after changing the file to see invalidation.

## Real videos
- Blocked by default on this machine because free disk is below MIN_FREE_GB_REAL (30 GB). Only ~26 GB free on C: and no secondary drive detected.
- To enable after adding storage: set CLIP_STORAGE_ROOT (or legacy STORAGE_ROOT) and/or MIN_FREE_GB_REAL in configuration/.env.

## Notes
- Originals are never modified.
- Whisper model is not auto-downloaded; if unavailable, transcript is labelled MOCK.
- n8n/Ollama are optional.
- No social publishing.
