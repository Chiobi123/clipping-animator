# Approval Workflow

## States
- generated -> clip pre-processed, ready for CapCut finishing
- final_imported -> final CapCut export imported
- approved -> exact imported render approved by human
- rejected -> rejected by human
- approval_invalidated -> previously approved render changed/missing

## Rules
- CapCut does not bypass approval.
- Only the exact final rendered version approved by the user is publishing-eligible.
- Approval stores fingerprint: sha256, size_bytes, mtime_ns, export path/id.
- Any post-approval change (hash/size/mtime mismatch or missing file) auto-records invalidation and marks clip approval_invalidated.
- Publishing is out of scope in Milestone 1; approval record is the gate.

## Actions (API/UI)
- Import final export (file upload) -> creates export record.
- Approve (requires clip + export id) -> records approval + fingerprint.
- Reject -> records rejection.
- Check status -> verifies fingerprint and invalidates if changed.
