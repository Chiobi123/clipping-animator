# Product Vision and Completion Roadmap

**Date:** 2026-12-26  
**Status:** Direction reset (planning only). No application code/DB/config/dashboard changed. No processing jobs started.  
**Basis:** Code inspection (`app/`, `frontend/`, tests/docs), milestone reports, and real Job #8 evidence (Dandadan 01 MKV, 23.95 min).

---

## 1) Original product vision (north star)

Build a local, human-approved AI video clipping and repurposing platform:

> A user uploads a long video or provides a supported video URL. The system analyses the content, identifies the most valuable moments, automatically creates short-form clips, prepares them for professional editing and publishing, and provides a human approval workflow.

Long-term target capabilities (vision, not all MVP):
- Long-form video ingestion (file + supported URL)
- Full-video AI analysis (speech + visual + audio)
- Speech transcription and understanding
- Intelligent identification of interesting moments
- Automatic clip selection with accurate boundaries
- Multiple clips per source video
- Automatic subtitles/captions
- Vertical and other platform-specific formats
- Thumbnails and publishing metadata
- Editing preparation and CapCut handoff
- Video preview and manual adjustments
- Approval, rejection and regeneration
- Social media account connections
- Publishing and scheduling approved clips
- Multiple channels and account management
- Performance analytics
- Trend discovery and content recommendations
- Workflow automation through n8n

**Non-negotiable constraints (still apply):** human approval mandatory before publishing; local backend only (`127.0.0.1`); no public tunnel/paid mandatory APIs; no CapCut internals modification; no Docker/n8n/Supabase unrelated changes; no secrets committed; 30GB free-disk guard for real jobs unchanged.

---

## 2) Complete user workflow (target)

1. **Ingest** — upload a long video or provide a supported URL (local file supported). System validates media and stores it.
2. **Analyze** — transcribe speech, detect scenes, measure visual/audio signals, generate candidate moments.
3. **Select** — produce ranked clip candidates with boundaries, scores, explanations, and warnings.
4. **Generate assets** — render clip previews/source/aspect variants, subtitles (SRT/ASS), thumbnails, metadata, CapCut handoff package.
5. **Review** — user previews clips, inspects transcript/explanation/QA signals, adjusts boundaries or requests regeneration where needed.
6. **Finish** — user optionally edits in CapCut Desktop using handoff package and exports final render.
7. **QA** — system runs export QA checks on the final render.
8. **Approve/Reject** — human approves or rejects the exact final render; post-approval change invalidates approval.
9. **Export/Publish** — approved final is exported/downloaded (MVP) and later published/scheduled to connected accounts (future), only after approval.
10. **Track** — performance analytics and trend feedback (future).

Current reality covers a partial 1→4→6→7→8 path for local/synthetic cases; steps 5 (real adjustment/regeneration), 9 (publishing), 10 are mostly missing.

---

## 3) Existing functionality and evidence

| Capability | Status | Evidence |
|---|---|---|
| FastAPI local backend + local dashboard | A (functional foundation) | `app/main.py`, routers, frontend; health/UI works at `127.0.0.1:8765`. |
| Video ingestion (upload/local path/URL via yt-dlp/synthetic) | B (works, limited hardening) | `routers/videos.py`; ffprobe validation; copies into storage; 30GB guard. Job #8 uploaded 711MB MKV successfully. |
| FFmpeg probe/audio extract/render/preview | A/B | `pipeline/ffmpeg.py`; Job #8 produced source/preview/9:16/1:1/16:9 outputs (ffprobe-validated). |
| Faster-Whisper local transcription (CPU/int8, no download) | B (real engine, quality-gated poorly) | `pipeline/transcribe.py`; Job #8 real `base.en`, `is_mock=0`, 216 segments, 1023 words, word timestamps. But wrong-language audio produced garbled content. |
| Word timestamps / SRT-JSON transcript artifacts | B | Real when model returns words; fallback timing can be fabricated in mock path. |
| Scene detection (PySceneDetect) | B | Job #8: 50 scenes detected. |
| Visual analysis (OpenCV sampled metrics) | B (measured but shallow) | Job #8: 120 samples, motion/brightness/black_ratio. No subject/face/saliency. |
| Audio analysis (ffmpeg volumedetect/silencedetect) | B | Used in handoff recommendations; heuristic labels. |
| Ollama advisory semantic hint + metadata generation | B (optional, bounded) | Job #8: one hint used (`llama3.2:3b`, available/used). Advisory only; no grounding. |
| Clip candidate selection + scoring + explanations | B (runs, not trustworthy on bad transcript) | `intelligence/select.py`/`scoring.py`; Job #8 produced 8 clips + 1 exclusion; scores/“hook/Q&A/emotion” were heuristic and misleading on garbled text. |
| Clip rendering + aspect variants | B | 8 clips x 5 media files exist for Job #8; copy-mode source has minor keyframe duration drift. |
| Subtitle generation (SRT/ASS) + handoff package | B | `pipeline/subtitles.py`, `handoff.py`; packages include media/subs/metadata/edit instructions/crop/audio/thumb. Clip 1 showed overlap/segmentation issues. |
| CapCut handoff (safe package) | A/B | Package generation real; no CapCut internals touched. No real CapCut import validation recorded for Job #8. |
| Export QA (ffprobe/ffmpeg checks) | B | `pipeline/qa.py`, endpoint exists; coarse thresholds; not run as enforced approval gate. |
| Human approval/rejection + invalidation fingerprint | B | `routers/approvals.py`; hash/size/mtime recorded; invalidates on change/missing. No reviewer identity; no forced QA-before-approve. |
| Job queue/status/logs (single heavy job) | A/B | Works; in-process polling thread, cancel supported. |
| Storage management / 30GB guard / drive-independent root | A | `services/storage.py`, config; real-job guard enforced. |
| Netlify static dashboard (disconnected-safe) | B | Frontend static mode blocks backend actions when disconnected; backend remains local. Auto-deploy link not fully confirmed. |
| Validation harness | B (useful, dev-oriented) | `app/validation/harness.py`, synthetic run passed; real guard probe behaved correctly. |
| Documentation corpus | A (but sprawling) | Many milestone/docs exist; can drift from product completion. |

**Real end-to-end evidence:** Job #8 completed end-to-end on a real 23.95-min video (probe→audio→Whisper→scenes→visual→select+Ollama→render/handoff, 8 clips, ~32m16s). This proves the pipeline runs; it also proves quality can be wrong while the system reports “done”.

---

## 4) Missing essential functionality (for an actually usable product)

### A. Essential (blocks initial usable product)
1. **Transcript/language reliability gate** — detect unsupported/low-confidence/wrong-language transcription; block or clearly downgrade clip selection/subtitles; never present garbled output as reliable.
2. **Clip review workflow that is usable on real outputs** — clear per-clip status, warnings (mock/low confidence/wrong language), transcript/clip alignment, easy preview, and obvious “not reliable” labeling.
3. **Regeneration/reprocess controls** — re-run analysis for a video (new job) from UI/API with visible reason; at minimum “regenerate candidates” (new job) and safe reprocess path.
4. **Manual clip adjustment (minimum viable)** — adjust start/end (or trim window) and re-render a clip without redoing the whole video; current system has no boundary edit endpoint/UI.
5. **Subtitle quality control** — fix overlaps/overlong cues/bad splits; basic readability/timing validation before handoff/export.
6. **Export/approval integrity hardening** — constrain `import-final-path` to allowed storage roots; require/strongly surface QA before approval; make “approved final = publishing-eligible” unambiguous.
7. **Real English-speech validation pass** — prove the actual clipping workflow on a supported-language real video (short/medium) with human review of clip quality.
8. **User-facing product flow cleanup** — one coherent path: ingest → process → review clips → import final → QA → approve/reject → download/export.

### B. Important but not first blocker
- Better boundary snapping (silence/scene/phrase-aware), dedupe quality, confidence calibration.
- Per-job stage metrics persisted in normal runs (not only harness).
- Handoff package manifest/checksums and clearer CapCut import verification.
- Better thumbnail selection (frame-quality based), metadata quality.
- Small-job performance improvements (chunked transcription progress, cleanup).

### C. Later / vision
- Social account connections, OAuth, publishing, scheduling, multi-channel management.
- Performance analytics, trend discovery, content recommendations.
- n8n-orchestrated product workflows (beyond existing local n8n availability).
- Advanced multilingual ASR/model management, speaker diarization, semantic understanding, subject-aware reframing.
- Dashboard redesign/enterprise multi-user features.

---

## 5) Current technical weaknesses (evidence-based)

1. **Wrong-language transcription failure (critical, observed).** Job #8: Japanese audio + `base.en` => real model output but garbled text, 60–132s gaps, misleading “hook/story/emotion” scores. No suitability/quality gate.
2. **Quality signals can lie.** Heuristic scores/labels look confident even when transcript is nonsense. “Semantic used” only means an advisory Ollama hint was returned.
3. **No manual correction loop.** User cannot adjust clip boundaries or regenerate a single clip; only whole new pipeline jobs exist via API.
4. **Subtitle defects.** Overlapping cues / awkward splits observed (clip 1). No subtitle QC gate.
5. **Boundary/render precision.** Copy-mode source cuts can drift by keyframe; re-encoded aspect outputs closer. No post-render duration QA gate.
6. **Approval/QA gaps.** QA exists but is not enforced before approval; `import-final-path` trusts a user-supplied path (should be constrained to allowed roots). No reviewer identity.
7. **Incomplete product surface.** No publishing/scheduling/accounts/analytics/trend/n8n workflow integration. “Published” storage dir exists but unused.
8. **Validation gap.** Strong on synthetic tests; weak on real supported-language footage. No human-viewed clip-quality acceptance.
9. **Process drift risk.** Too many milestone/docs artifacts relative to missing product-loop features (adjust/regenerate/quality gate).

---

## 6) Initial usable product definition (MVP target)

The initial usable product is **not** the full vision. It is a reliable local clipping workflow for **supported-language (initially English/clear speech) videos**:

A local user can:
1. Upload a long video or provide a supported URL/local path.
2. Run analysis and receive clip candidates (with honest quality status).
3. Preview clips and inspect transcript, scores, warnings, and handoff assets.
4. See subtitles and editing/handoff assets per clip.
5. Make a basic adjustment (at least re-run/regenerate; ideally trim boundaries for a clip) when a candidate is off.
6. Approve or reject each clip’s final render after import and QA.
7. Export/download/use the approved final clips (CapCut handoff + approved final files). 

**MVP reliability rules:**
- If transcription is mock, wrong-language, or low-confidence, the system must label results **unreliable** and avoid presenting them as intelligent picks.
- No social publishing required for MVP.
- No fake “virality/semantic understanding” claims.
- Human approval remains mandatory.

**Out of MVP:** social accounts/publishing/scheduling, analytics, trend discovery, multi-channel, advanced multilingual model stack, full dashboard redesign.

---

## 7) Capability classification (A–E)

Legend: **A** implemented+sufficient (for MVP) | **B** implemented but needs improvement | **C** essential missing | **D** important future | **E** optional/postpone.

| Capability | Class | Purpose in product | Current status (evidence) | What remains | Depends on | Blocks MVP? |
|---|---|---|---|---|---|---|
| Local FastAPI backend / job model | A | Runs the product locally | Routers + DB + job queue work | Minor hardening only | — | No (done) |
| Storage root + 30GB guard | A | Safe local disk use | `storage.py`, enforced | Keep; maybe clearer preflight estimates | — | No (done) |
| Video ingestion (upload/local/URL) | B | Get source media in | Works; URL via yt-dlp; basic validation | Better errors/limits/URL feedback/progress honesty | storage/ffprobe | Partial |
| FFmpeg probe/extract/render | B | Core media engine | Works; Job #8 rendered outputs | Keyframe-aware cuts, duration validation | ffmpeg | Partial |
| Whisper transcription (local) | B | Speech/text for clips/subs | Real engine works; wrong-language unreliable (Job #8) | Language/quality gating, honest status | model/audio | **Yes** |
| Word timestamps/subtitle base | B | Timing for subs/cuts | Present | Validate on supported speech; handle missing/low quality | transcription | Yes |
| Scene detection | B | Candidate boundaries/context | PySceneDetect works | Tune/fallback only as needed | ffmpeg | No |
| Visual analysis | B | Visual quality signals | Sampled OpenCV metrics | Keep simple; no advanced CV now | ffmpeg | No |
| Audio analysis | B | Silence/loudness hints | ffmpeg volumedetect/silencedetect | Minor QC use | ffmpeg | No |
| Ollama advisory hint/metadata | B | Optional assist | Bounded optional; used in Job #8 | Keep advisory; never block core | Ollama | No |
| Candidate selection/scoring | B | Pick moments | Heuristic end-to-end | Quality gates, better boundaries, less misleading on bad input | transcript/scenes | **Yes** |
| Duplicate/overlap control | B | Avoid repeated clips | Basic lexical+overlap | Improve only after quality gate | selection | Partial |
| Subtitle generation (SRT/ASS) | B | Captions/handoff | Generated; overlap/format defects seen | Overlap/fix chunking/validation | transcript timing | **Yes** |
| Aspect renders (9:16/1:1/16:9) | B | Platform formats | FFmpeg center crop/pad renders exist | Duration/visual QA; no smart reframing yet | ffmpeg | Partial |
| Thumbnail generation | B | Preview/publish asset | Basic frame grab in handoff | Better frame selection later | ffmpeg | No |
| CapCut handoff package | B | Editing workflow | Safe package generated | Manifest/checksum, real import validation | clip assets | Partial |
| Preview in dashboard | B | Human review | Clip preview endpoint/UI exists | Better review detail/warnings/regenerate controls | clips API | **Yes** |
| Manual clip boundary adjustment | C | Fix bad AI cuts | Not implemented (no endpoint/UI) | Add trim start/end + re-render clip | ffmpeg/job model | **Yes** |
| Regenerate candidates / reprocess | C (partial via new job) | Recover from bad run | Can process video again (new job) but no clear “regenerate” UX/single-clip regen | Add explicit regenerate/reprocess actions + preserve history | jobs API/UI | **Yes** |
| QA before approval (enforced/surfaced) | B/C | Prevent bad finals | QA endpoint exists; not enforced | Require QA run/acknowledge; show status in approval UI | QA/export | **Yes** |
| Approval/rejection + invalidation | B | Human gate | Works with fingerprint invalidation | Constrain import path; clearer state machine | exports DB | Partial |
| Export/download approved final | B | Usable output | Import final + file serving exist | Clear “download approved final”/package UX | approvals | Partial |
| Publishing eligibility (no publishing) | B | Safety gate | Status/approval record only | Keep explicit; no publisher | approvals | No |
| Social account connections | E | Future publishing | Not implemented | Defer | publishing design | No |
| Publishing/scheduling | E | Future distribution | Not implemented | Defer | accounts/approval | No |
| Analytics/performance tracking | E | Future optimization | Not implemented | Defer | publishing | No |
| Trend discovery/recommendations | E | Future ideation | Not implemented | Defer | analytics | No |
| n8n workflow automation (product) | D/E | Orchestration | n8n exists locally but no product workflow integrated | Defer until core loop solid | core API stability | No |
| Multi-channel/account management | E | Scale publishing | Not implemented | Defer | accounts | No |
| Advanced multilingual ASR | D | Broader language support | English-only model used; failure on Japanese | Later: language detection + model selection policy (no auto-download) | model policy | No (for English MVP) |
| Subject-aware reframing / semantic understanding | E | Higher edit quality | Heuristic center crop only | Defer | CV models | No |

---

## 8) Prioritised implementation roadmap (finish the product)

### Phase 0 — Direction lock (this document)
- **Do now:** agree MVP = reliable local clipping workflow for supported speech; defer publishing/analytics/trends/multilingual expansion.
- **Acceptance:** roadmap approved.

### Milestone P1 — Truthful processing & quality gates (highest priority)
**Purpose:** prevent “successful” jobs that produce misleading garbage.  
**Scope:**
- Detect/record transcript reliability: model, language, is_mock, word/segment density, gap ratio, avg confidence/logprob (available from faster-whisper segments), language mismatch/wrong-language signal.
- If unreliable/unsupported: mark job/clip output as **unreliable** (DB field or result metadata surfaced), skip/limit “intelligent” claims, still keep raw artifacts.
- Add subtitle overlap/length/timing validation/fix in generation.
- Add render duration consistency check (source copy vs requested window) and log warning/fail-safe.
- UI: show reliability warnings prominently on Analysis/Clips.
**Acceptance:** Job-like Japanese/empty/low-confidence cases are labeled unreliable; no overlapping SRT cues; English mock/real status is explicit.
**Blocks MVP:** yes.

### Milestone P2 — Real review & correction loop
**Purpose:** make the workflow usable by a human.  
**Scope:**
- Clip detail: show preview, transcript excerpt, warnings, boundaries, handoff/QA/download actions clearly.
- “Regenerate candidates” (new job) button wired to existing process endpoint with confirmation.
- Minimum manual adjustment: API/UI to update clip start/end (clamped) and re-render that clip + regenerate its subtitles/handoff/preview (single-clip reprocess), preserving history.
- Recompute/refresh clip status after regeneration.
**Acceptance:** user can fix one bad clip without rerunning whole video; regenerate creates a new job.
**Blocks MVP:** yes.

### Milestone P3 — Approval/export hardening
**Purpose:** make approval mean something.  
**Scope:**
- Constrain `import-final-path` to allowed storage roots.
- QA visible in approval flow; require QA run before approve (or explicit override with warning logged) — product decision, default to require run.
- “Download approved final / open handoff folder path” affordances.
- Clear status labels: generated / final imported / QA pass-fail / approved / rejected / invalidated.
**Acceptance:** cannot approve missing/changed file; path import cannot read outside allowed roots; QA result visible.
**Blocks MVP:** yes.

### Milestone P4 — Supported-language real validation (English/clear speech)
**Purpose:** prove the MVP on a real supported input.  
**Scope:**
- Run one real English-speaking short/medium video end-to-end (user-provided).
- Human-review clip quality: boundaries, transcript accuracy, subtitle readability, handoff usefulness.
- Fix only issues that block this workflow.
- Record results in a milestone report.
**Acceptance:** at least 3 usable clips with acceptable transcript/subtitles/boundaries and a completed approve flow.
**Blocks MVP:** yes.

### Milestone P5 — Packaging/polish for initial release (local)
**Purpose:** make it repeatable.  
**Scope:**
- Startup/runbook checks, error messages, storage preflight clarity.
- “Initial usable product” doc + simple user guide for the real workflow.
- Optional: persist per-stage timings in normal jobs (low effort).
**Acceptance:** a new local session can follow docs to process, review, approve, export.
**Blocks MVP:** partially.

### Later (post-MVP)
- P6: Better ranking/boundaries (silence/scene aware) using real validation data.
- P7: Optional multilingual model policy (explicit, no auto-download) only after MVP stable.
- P8: n8n product automation (trigger/status webhooks) — local only.
- P9: Publishing/scheduling/accounts (design + approvals + platform compliance) — separate program.
- P10: Analytics/trends/recommendations.

---

## 9) Features to postpone (explicit)

- Social media OAuth/account connections, publishing, scheduling, multi-channel management.
- Analytics dashboards, trend discovery, recommendation engines.
- Advanced multilingual transcription infrastructure / model downloading / auto model switching.
- Speaker diarization, face/subject tracking, semantic video understanding, “viral prediction”.
- Major dashboard redesign or SaaS/cloud control plane.
- Auto-editing inside CapCut or CapCut project internals generation.
- Enterprise auth/multi-user/roles (beyond local single-user).

---

## 10) Dependencies and acceptance criteria

| Milestone | Depends on | Key acceptance criteria |
|---|---|---|
| P1 Quality gates | Existing pipeline/DB | Unreliable transcript cases flagged; no subtitle overlap; duration drift checked; UI shows warnings. |
| P2 Review/correction | P1 (trust labels), existing render/handoff | Regenerate action works; single-clip trim+rerender works; artifacts updated. |
| P3 Approval hardening | Existing approvals/QA | QA required/visible; path constrained to allowed roots; invalidation still works. |
| P4 Real validation | P1-P3, user-provided English video, >=30GB free | End-to-end supported-language run produces >=3 usable clips; human-approved final export recorded. |
| P5 Release polish | P4 | Fresh runbook succeeds; docs match real workflow. |

**Global acceptance for “initial usable product”:**
- Real supported-language video processed end-to-end locally.
- Candidates are previewable and honestly labeled.
- User can correct/regenerate at least minimally.
- Subtitles/handoff assets are usable.
- QA + human approval gate works on exact final render.
- No false claim that unsupported-language output is reliable.

---

## 11) Clear recommendation — next development milestone

**Next milestone: P1 — Truthful processing & quality gates.**

**Why this is next (not P2/P3/multilingual):** the core pipeline already runs, but Job #8 proved it can produce confident-looking, unusable output when transcription is wrong for the audio language. Building more UI/regeneration on top of untrustworthy analysis will create more rework. P1 makes the system honest and safe; P2 then makes it correctable; P4 proves it on a supported real video.

**P1 minimum scope (do not expand):**
1. Transcript reliability metadata + gate (language/model confidence/gap/word-density/is_mock) surfaced in job/clip results and UI.
2. Block or mark “unreliable” candidate scoring when transcript quality fails thresholds (especially wrong-language/low-signal).
3. Fix subtitle overlap/segmentation and add basic subtitle validation.
4. Add source-render duration sanity check/log.

**Explicitly not in P1:** model downloads, multilingual model support, dashboard redesign, publishing, n8n workflows, subject-aware reframing.

After P1, proceed to **P2 (review/correction loop)**, then **P3 (approval hardening)**, then **P4 (real English validation)**.

---

## 12) Execution status update (2026-12-26)

| Milestone | Status | Actual result |
|---|---|---|
| P1 Truthful processing & quality gates | Implemented | Reliability heuristics/warnings, unreliable-transcript scoring cap, subtitle overlap hardening, render sanity checks, UI warnings. Tests passing. |
| P2 Intelligent clipping engine | Partial increment | Existing heuristic engine retained; reliability-aware selection added. No new semantic model/diarization. |
| P3 Editing & customisation | Partial increment | Added single-clip rerender (adjust boundaries) API+UI and regenerate-new-job action. No full subtitle editor/style picker/version compare UI. |
| P4 Export & QA | Partial increment | Existing QA retained; import-final-path constrained to allowed roots; sanity checks added. QA not hard-blocking. |
| P5 Complete workflow | Partial increment | Core local workflow connected (ingest→process→preview/adjust/rerender→import final→QA→approve/reject). Real supported-language E2E validation not run in this pass. |

**Honest completion state:** initial usable product is **not fully complete**. Core technical workflow is present, but P4 real supported-language validation and some P3 editing controls remain incomplete.

**2026-12-26 post-Job9 fixes (verified, not committed):** ffmpeg cuts now re-encode for accurate duration (fixes copy-mode drift); selection adds gap/low-coverage penalty and caps confidence (addresses scene/gap/overconfident scoring seen in Job #9); subtitle long-cue normalization already in P1 code for new runs. Regression tests added (`tests/test_p1_p2_fixes.py`). Job #9 itself not reprocessed.

---

## Evidence references

- Pipeline: `app/services/pipeline.py`, `app/pipeline/*`, `app/pipeline/intelligence/*`
- API/UI: `app/routers/videos.py`, `clips.py`, `approvals.py`, `jobs.py`; `frontend/app.js`
- Storage/guard: `app/services/storage.py`
- Validation: `app/validation/harness.py`, `tests/test_milestone6_harness.py`
- Real run: `documentation/MILESTONE_6_3_REAL_VIDEO_QUALITY_ASSESSMENT.md` (Job #8, Dandadan MKV, completed but transcript unreliable due to English-only model on Japanese audio)
- Prior audit: `documentation/CORE_ENGINE_COMPLETION_ROADMAP.md`
- Netlify: `documentation/NETLIFY_DEPLOYMENT.md`, `documentation/MILESTONE_5_4_VISUAL_QA_REPORT.md`
