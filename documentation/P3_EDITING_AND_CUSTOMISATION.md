# P3 — Editing and Customisation (Increment)

Date: 2026-12-26

## Added
- **Clip boundary adjustment + re-render API:** `POST /api/clips/{id}/rerender` (start_s/end_s). Re-renders source/preview/aspect variants, regenerates subtitles from stored transcript, rebuilds handoff package, updates clip record.
- **Dashboard clip controls:** start/end inputs + "Re-render adjusted clip" + "Regenerate candidates (new job)" in clip detail.
- **Existing workflow preserved:** preview, handoff details, download source, import final, approve/reject/check status, QA.

## Existing (kept)
- CapCut handoff package generation (safe, no CapCut internals modification).
- Manual import of final CapCut export.

## Not fully implemented
- In-app subtitle text/timing editor (SRT can be edited in CapCut/handoff; no dedicated subtitle editor UI).
- Side-by-side version comparison UI.
- Subtitle style picker UI (presets exist in backend; no UI selector).
- In-browser crop/zoom editor.
