# P5 — Complete Product Workflow (Increment)

Date: 2026-12-26

## Workflow status (actual)

VIDEO INPUT -> upload/local/URL/synthetic (works)  
VIDEO ANALYSIS -> probe/audio/transcribe/scenes/visual (works)  
CONTENT UNDERSTANDING -> heuristic scoring + optional Ollama advisory (works, limited)  
INTELLIGENT MOMENT DISCOVERY -> candidate selection/ranking (works, quality depends on transcript reliability)  
CLIP GENERATION -> FFmpeg renders + aspect variants + handoff (works)  
SUBTITLE AND EDITING PREPARATION -> SRT/ASS/handoff/thumbnail (works)  
CLIP PREVIEW -> dashboard preview (works)  
CUSTOMISATION -> boundary adjust + re-render endpoint/UI (basic); subtitle style/text editor UI not complete  
REGENERATION WHEN REQUIRED -> regenerate candidates (new job) + single-clip rerender (works)  
QUALITY ASSURANCE -> QA endpoint/UI/report (works, not hard-blocking)  
USER REVIEW -> approval/rejection/check status (works)  
FINAL EXPORT -> import final render + download/export file endpoints (works)

## What is coherently usable now
- Local ingest/process/review/adjust/re-render/import-final/QA/approve-reject flow for supported-language videos.
- Honest warnings when transcript is mock/unreliable.

## Not complete
- Full subtitle editor UI, style selector UI, side-by-side version compare.
- Hard QA gate before approval.
- Real supported-language end-to-end validation in this run (no new real media processed; Job #8 evidence shows wrong-language failure case).
- Social publishing/scheduling/accounts/analytics (out of scope).
