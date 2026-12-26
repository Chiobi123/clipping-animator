# CapCut Desktop Integration

**Date:** 2026-12-26  
**Status:** Inspected (read-only). No CapCut files modified. No project generation performed/tested yet.

## 1) Detected CapCut installation

| Item | Value |
|---|---|
| Installed | Yes (CapCut Desktop) |
| Install path | `C:\Users\pc\AppData\Local\CapCut\` |
| App executable (launcher) | `C:\Users\pc\AppData\Local\CapCut\Apps\CapCut.exe` |
| Versioned executables | `Apps/9.9.0.4252/CapCut.exe`, `Apps/10.0.0.4298/CapCut.exe`, `Apps/10.1.0.4336/CapCut.exe` |
| Active version (ProductInfo.xml / Configure.ini) | **10.1.0.4336** (`appver=10.1.0`, `current_version=10.1.0.4336`) |
| User data | `C:\Users\pc\AppData\Local\CapCut\User Data\` |
| Project drafts | `C:\Users\pc\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft\` |
| Draft index | `...\com.lveditor.draft\root_meta_info.json` |
| Videos dir | `C:\Users\pc\AppData\Local\CapCut\Videos\` |

## 2) Observed project format (inspection only)

Each draft is a folder containing (observed): `draft_content.json`, `draft_meta_info.json`, `draft_cover.jpg`, `draft_agency_config.json`, `draft_biz_config.json`, `draft_settings`, `Resources/`, `Timelines/`, etc.  
`draft_content.json` is JSON with top-level keys including `tracks`, `materials`, `canvas_config`, `keyframes`, `config`, `duration`, `fps` (schema is complex and versioned).  
`root_meta_info.json` indexes drafts (paths, ids, names).

**Implication:** format is technically inspectable JSON, but **undocumented and version-sensitive**. Generating/modifying it is feasible only as best-effort and must be validated by opening in CapCut.

## 3) Supported/verified integration methods

| Method | Feasibility | Verification status | Notes |
|---|---|---|---|
| Manual import of media into CapCut UI | Supported (native) | Not runtime-tested in this audit (no UI automation) | Safest. User drags prepared assets. |
| Prepare organized asset package + SRT + edit sheet | Fully feasible | Feasible now (file-system only) | **Primary MVP fallback / default handoff.** |
| Open CapCut / open asset folder via Windows shell | Feasible | Not executed (would launch app) | Can be offered as convenience action. |
| CLI automation (`CapCut.exe --help` / args) | Not evidenced | Probed; no usable CLI help observed | Do not assume CLI support. |
| Official public CapCut Desktop API | None found/assumed | N/A | **Do not assume.** |
| Auto-generate CapCut draft project (JSON) | Technically possible but risky | **NOT verified** (no draft generated/opened) | Undocumented schema; version-sensitive; touches user draft index. Only attempt with explicit permission + backup + open-test. |
| UI automation (pywinauto) | Possible in principle | Not implemented/tested | Brittle; last resort only. |

## 4) Verified capabilities (from product/format inspection)

- CapCut Desktop 10.1.0.4336 is installed and launches as a desktop editor (binary present).
- Draft/project storage is local and JSON-based (inspectable).
- CapCut (as an editor) supports the required finishing operations in UI: subtitles/captions styling, animated captions, transitions, effects, zoom effects, background music, visual enhancements, export. (Capability based on product function; per-project automation not verified.)

## 5) Automation limitations / risks

- **No official public desktop API.** No supported automation contract.
- **Draft schema is undocumented/versioned.** Generated projects may fail to open or lose data across CapCut updates.
- **`root_meta_info.json` is shared state.** Writing it incorrectly could hide/break existing projects. Never touch without backup and explicit permission.
- **No CLI confirmed.** Cannot rely on command-line import/render.
- **UI automation is brittle** (layout/version changes, focus, timing).
- **CapCut internal app files must not be modified** (complied with).

## 6) Safe integration design (adopted)

**CapCut = primary professional finishing editor. FFmpeg/Python = automated pre-production.**

Pipeline:
1. Python + Faster-Whisper + PySceneDetect/OpenCV analyze and select clips (timestamps/metadata/subtitles).
2. FFmpeg prepares assets (trimmed source clips, proxies, audio-normalized renders, resized presets, SRT/ASS).
3. System generates a **CapCut Handoff Package** per clip/job:
   - `clip_source.mp4` (trimmed)
   - `subtitles.srt` (+ optional ASS)
   - `edit_instructions.md` (timestamps, hook, cuts, caption style notes, music cue, aspect ratio, export target)
   - `metadata.json` (title/description/hashtags/candidates)
   - `assets/` (music placeholder path, thumbnails)
4. User opens package in CapCut Desktop, finishes (captions/effects/transitions/zoom/music), exports final render.
5. Final render is dropped into `storage/approved/` (or selected via dashboard) with manifest.
6. **Human approval gate:** only the exact final rendered version the user approves enters publishing queue. Any post-approval change invalidates approval.

## 7) Manual fallback procedure (guaranteed)

If automated CapCut project generation is unavailable/unreliable:
1. Open job folder `storage/generated_clips/<job>/capcut_handoff/`.
2. In CapCut, create/open project and import `clip_source.mp4` (+ `subtitles.srt` if desired).
3. Follow `edit_instructions.md` for cuts/captions/effects/music/export.
4. Export final video to `storage/approved/<job>/final.mp4`.
5. Mark approved in the review manifest (dashboard/CLI step in Milestone 1).

This fallback keeps the rest of the system functional even when CapCut automation is not possible.

## 8) Testing results

| Test | Result |
|---|---|
| CapCut install detection | PASS (found at LocalAppData path) |
| Version detection | PASS (10.1.0.4336 active) |
| Project directory discovery | PASS (`com.lveditor.draft`, root_meta_info.json present) |
| Draft format inspection (read-only) | PASS (JSON schema observed; complex/undocumented) |
| CLI probe | NO USABLE CLI observed |
| Draft generation/open test | NOT RUN (requires explicit permission; risky to draft index) |
| UI automation | NOT RUN |

## 9) Next CapCut-specific step (only with permission)
- Build the **CapCut Handoff Package** generator (safe, file-only). 
- Optional experiment (explicit permission required): generate a *new* draft folder + backup `root_meta_info.json`, then ask user to open CapCut and confirm it loads. No experiment without approval.

## 10) Milestone 1 implementation status
- **Implemented (safe):** CapCut Handoff Package generator creates per-clip `capcut_handoff/` with `subtitles.srt`, `edit_instructions.md`, `metadata.json` plus pre-processed clip/aspect renders in the clip folder.
- **Verified:** package generated in synthetic pipeline test (`storage/generated_clips/video_1/clip_01/capcut_handoff/`).
- **Not implemented (by design):** CapCut draft JSON generation, CapCut UI automation, any modification to CapCut install/project index.
- **Manual finish path:** open handoff folder -> import into CapCut Desktop -> edit/finish -> export final render -> import into ClipForge Review & Approval.
