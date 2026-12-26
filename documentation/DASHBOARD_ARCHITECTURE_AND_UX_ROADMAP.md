# Dashboard Architecture & UX Roadmap (Milestone 5.4)

Status: **assessment only** (no redesign/backend feature work started). Grounded in current repo state (`main`, e737114+).

## Current state (actual)

### Frontend (static, `frontend/` served by FastAPI locally / Netlify static)
- Single-page vanilla JS dashboard (`index.html`, `app.js`, `styles.css`, `config.js`).
- Tabs: Overview, Video library, Upload/URL, Processing queue, Analysis results, Generated clips, Review & approval, History, Settings.
- Netlify mode: disconnected/demo-safe (no backend, no fake data, actions disabled). Local mode: same-origin API.

### Backend (local FastAPI, `app/`)
- Routers: `system`, `videos`, `jobs`, `clips`, `approvals`.
- APIs (existing): health/storage/services/overview, videos list/detail/upload/local/url/synthetic, jobs list/detail/cancel/process-video/logs, clips list/detail/preview/download-source/handoff, exports file/qa, approvals list/import-final/import-final-path/approve/reject/approval-status.
- DB (SQLite): `videos`, `jobs`, `transcripts`, `scenes`, `clips`, `exports`, `approvals`, `logs`, `settings`.
- Pipeline: FFmpeg probe/normalize, Faster-Whisper transcript (local model, cached), PySceneDetect/OpenCV scenes, heuristic/multimodal intelligence + optional Ollama advisory, subtitles, editing/render prep, export QA, CapCut handoff v2 package.

### Not present
- No auth/users/roles, no public backend, no cloud DB/storage, no publishing/scheduling/analytics, no social accounts, no real browser E2E suite in repo, no multi-project workspace model.

## Proposed structure assessment

Legend: **Exists** / **Partial** / **Missing**. "Can add without breaking" assumes additive routes/UI and feature flags; no schema-destructive changes.

### A. WORKSPACE
| Section | Status | What exists | Gaps / backend needed | Risk |
|---|---|---|---|---|
| Overview | Partial | `/api/system/overview`, health/storage/services, recent jobs, storage guard banner | Real metrics cards limited to local counts; no project-level KPIs; needs careful empty/disconnected states | Low |
| Video Library | Partial | `/api/videos`, detail endpoint; list + status + basic metadata | No thumbnails/posters, no search/filter/sort/pagination, no bulk actions, no delete/archive policy (must preserve originals) | Low |
| Import Videos | Partial | upload/local path/URL/synthetic endpoints | URL depends on local yt-dlp/network; no drag-drop progress/resumable upload; no import validation UX beyond errors | Low-Med |
| Processing Queue | Partial | jobs list/detail/cancel/logs, one-heavy-job model | No per-stage timeline UI, no retry/requeue endpoint, no SSE/websocket live updates (polling only) | Low |

### B. AI WORKSPACE
| Section | Status | What exists | Gaps / backend needed | Risk |
|---|---|---|---|---|
| AI Video Analysis | Partial | transcript/scenes/clips stored; analysis view reads video detail | No dedicated analysis endpoint/summary object; limited visualization (no timeline/scene map/waveform) | Low |
| Clip Discovery | Partial | clips generated with scores/rationale/metadata | No dedicated "discovery" API (uses clips); no compare/rerank controls beyond regenerate job | Low |
| Clip Details & Selection | Partial | clip detail, preview/download-source, handoff | Preview depends on local file paths; no side-by-side compare, no selection basket | Low |
| Editing Intelligence | Partial | editing/QA/handoff metadata in pipeline | Intelligence is heuristic/advisory; must label as AI-assisted estimates, not truth; no editable rules UI | Med (trust/UX) |
| CapCut Editing Handoff | Exists (v2) | `/api/clips/{id}/handoff`, package files/folder structure | No "open folder" from web (local only), no handoff history/version UI polish | Low |

### C. PRODUCTION
| Section | Status | What exists | Gaps / backend needed | Risk |
|---|---|---|---|---|
| Generated Clips | Partial | clips list/detail/preview/download/filter | No thumbnails, no bulk approve/export, no pagination | Low |
| Export & Quality Assurance | Partial | import final, export QA endpoint, approval-status invalidation | QA is local/ffprobe+rules; no rich QA report UI, no export presets management UI | Low-Med |
| Review & Approval | Exists | approvals endpoints + UI + invalidation on post-approval change | Needs clearer audit trail UI, filters, export/clip linkage visibility | Low |
| Production History | Partial | jobs/logs/approvals exist | No unified event timeline/audit view; needs aggregation endpoint or client-side join | Low |

### D. AUTOMATION (future / mostly missing)
| Section | Status | What exists | Gaps / backend needed | Risk |
|---|---|---|---|---|
| Workflow Automation | Missing | n8n exists locally (separate) but no app integration | Needs explicit n8n webhook contract + status mapping; must not change n8n instance | Med |
| Publishing | Missing | none | Out of scope until approved; requires platform APIs/credentials/policy review | High |
| Scheduling | Missing | none | Depends on publishing + auth + job scheduler model | High |
| Analytics | Missing | none | Must not show fake analytics; needs real event collection design | Med |

### E. SYSTEM
| Section | Status | What exists | Gaps / backend needed | Risk |
|---|---|---|---|---|
| Settings | Partial | read-only settings view from health | Editable settings need validation, persistence policy, secret handling; keep secrets out of UI/Git | Med |
| AI Models & Configuration | Partial | whisper/ollama configured in env/health | No model manager UI; no downloads (policy); show only detected/local state | Med |
| Storage Management | Partial | storage health + guard | No per-folder usage breakdown, cleanup policies must never delete originals/approved exports | Med |
| System Health | Partial | health/services/storage endpoints | No live heartbeat/history, no disk trend, no dependency version panel beyond basic | Low |

## UX/visual direction (for next redesign phase)
- Video-production workspace aesthetic: dark neutral surfaces, strong typography, dense but readable panels, clear status chips.
- Keep disconnected/local state explicit.
- Never show fake analytics/processing results.
- Clip cards: thumbnail/poster, duration, score label ("AI-assisted score"), status, actions.
- Tables: sticky headers, overflow-x wrapper, mobile card fallback for dense rows.
- Navigation: desktop sidebar; mobile collapsible drawer (deferred defect).
- Accessibility: focus states, contrast, >=36px touch targets, labels, keyboard nav.

## Recommended implementation order (smallest safe increments)
1. **UI foundation pass (no backend):** responsive table wrappers, mobile nav drawer, consistent empty/loading/error states, disconnected-state polish, remove any ambiguous controls.
2. **Read-model dashboard polish:** overview cards from existing overview/health/jobs; clip cards/thumbnails (generated locally), better job/clip/approval lists using existing APIs.
3. **Analysis/clip detail UX:** timeline/scene/clip detail views using existing video detail + handoff/QA data; clearly label AI-assisted scores.
4. **Queue/history reliability UX:** polling refresh, job detail/log view, cancel/retry (retry only if backend endpoint added safely).
5. **Settings/system (read-only -> controlled):** storage/system panels; editable non-secret settings only after validation/persistence design.
6. **n8n integration (explicit contract):** only after webhook/status design; no n8n changes without approval.
7. **Publishing/scheduling/analytics:** last; requires auth, credentials, policy, and real data sources. Do not stub with fake UI.

## Guardrails
- Preserve Milestones 1–5.3 behavior and local app at 127.0.0.1:8765.
- No public backend/Ollama/DB exposure, no tunnels, no paid deps.
- No real-footage processing, no model downloads, 30GB guard unchanged.
- No CapCut internal automation; handoff package only.
