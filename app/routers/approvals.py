from __future__ import annotations
import json, shutil
from pathlib import Path
from fastapi import APIRouter, HTTPException, Form, UploadFile, File, Request
from ..db import q, q1, ex, now
from ..services.storage import sub, safe_name, sha256_file, storage_root
from ..pipeline.qa import analyze_export
from ..services.auth import get_current_user, owner_where, assert_owner

router = APIRouter()

def _check_invalidation(clip: dict) -> dict:
    # if latest approval was approved, verify the approved export still matches
    last = q1("SELECT * FROM approvals WHERE clip_id=? ORDER BY id DESC LIMIT 1", (clip["id"],))
    if not last or last["decision"] != "approved":
        return {"invalidated": False}
    exp = q1("SELECT * FROM exports WHERE id=?", (last["export_id"],)) if last.get("export_id") else None
    if not exp:
        return {"invalidated": True, "reason": "Approved export record missing"}
    p = Path(exp["path"])
    if not p.exists():
        _invalidate(clip["id"], last["id"], "Approved file missing")
        return {"invalidated": True, "reason": "Approved file missing"}
    stat = p.stat()
    same = (str(stat.st_mtime_ns) == str(last.get("approved_render_mtime_ns")) and int(stat.st_size) == int(exp.get("size_bytes") or -1) and sha256_file(p) == (last.get("approved_render_hash") or ""))
    if not same:
        _invalidate(clip["id"], last["id"], "Approved file changed after approval")
        return {"invalidated": True, "reason": "Approved file changed after approval"}
    return {"invalidated": False}

def _invalidate(clip_id: int, approval_id: int, reason: str):
    ex("INSERT INTO approvals(clip_id,export_id,decision,note,approved_render_hash,approved_render_mtime_ns,created_at) VALUES (?,?,?,?,?,?,?)",
       (clip_id, None, "invalidated", f"Auto-invalidated: {reason} (prev approval {approval_id})", None, None, now()))
    ex("UPDATE clips SET status=? WHERE id=?", ("approval_invalidated", clip_id))

@router.get("/api/approvals")
def list_approvals(request: Request):
    user = get_current_user(request)
    where, args = owner_where(user, 'c')
    return q(f"""SELECT a.*, c.idx as clip_idx, c.video_id, v.filename as video_filename
                FROM approvals a
                LEFT JOIN clips c ON c.id=a.clip_id
                LEFT JOIN videos v ON v.id=c.video_id
                WHERE {where}
                ORDER BY a.id DESC LIMIT 500""", args)

@router.post("/api/clips/{clip_id}/import-final")
async def import_final(clip_id: int, request: Request, file: UploadFile = File(...), note: str = Form("")):
    user = get_current_user(request)
    clip = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(clip, user, "Clip")
    name = safe_name(file.filename or f"final_clip_{clip_id}.mp4")
    dest_dir = sub("approved") / f"clip_{clip_id}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{int(__import__('time').time())}_{name}"
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    stat = dest.stat()
    digest = sha256_file(dest)
    export_id = ex("INSERT INTO exports(clip_id,path,size_bytes,sha256,mtime_ns,imported_at,is_final,owner_user_id) VALUES (?,?,?,?,?,?,1,?)",
                   (clip_id, str(dest), stat.st_size, digest, stat.st_mtime_ns, now(), clip.get('owner_user_id')))
    ex("UPDATE clips SET status=? WHERE id=?", ("final_imported", clip_id))
    return {"export_id": export_id, "path": str(dest), "sha256": digest}

@router.post("/api/clips/{clip_id}/import-final-path")
def import_final_path(clip_id: int, request: Request, path: str = Form(...), note: str = Form("")):
    # allow importing a file that is already on disk (must be within allowed storage roots)
    user = get_current_user(request)
    clip = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(clip, user, "Clip")
    src = Path(path).resolve()
    from ..services.storage import allowed_roots
    if not any(str(src).lower().startswith(str(r).lower()) for r in allowed_roots()):
        raise HTTPException(403, "Path outside allowed storage roots")
    if not src.exists() or not src.is_file():
        raise HTTPException(400, "File not found")
    # copy into approved storage
    name = safe_name(src.name)
    dest_dir = sub("approved") / f"clip_{clip_id}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{int(__import__('time').time())}_{name}"
    shutil.copy2(src, dest)
    stat = dest.stat(); digest = sha256_file(dest)
    export_id = ex("INSERT INTO exports(clip_id,path,size_bytes,sha256,mtime_ns,imported_at,is_final,owner_user_id) VALUES (?,?,?,?,?,?,1,?)",
                   (clip_id, str(dest), stat.st_size, digest, stat.st_mtime_ns, now(), clip.get('owner_user_id')))
    ex("UPDATE clips SET status=? WHERE id=?", ("final_imported", clip_id))
    return {"export_id": export_id, "path": str(dest), "sha256": digest}

@router.post("/api/clips/{clip_id}/approve")
def approve_clip(clip_id: int, request: Request, export_id: int = Form(...), note: str = Form("")):
    user = get_current_user(request)
    clip = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(clip, user, "Clip")
    exp = q1("SELECT * FROM exports WHERE id=? AND clip_id=?", (export_id, clip_id))
    if not exp: raise HTTPException(400, "Export not found for this clip")
    p = Path(exp["path"])
    if not p.exists(): raise HTTPException(400, "Export file missing")
    # Hard QA gate: require QA report and block failed QA (manual review still required).
    qa_path = p.with_suffix('.qa.json')
    if not qa_path.exists():
        raise HTTPException(400, "QA report missing. Run QA before approval.")
    try:
        qa_report = json.loads(qa_path.read_text(encoding='utf-8'))
    except Exception:
        raise HTTPException(400, "QA report unreadable. Re-run QA before approval.")
    if not qa_report.get("ok", False):
        raise HTTPException(400, f"QA failed: {'; '.join(qa_report.get('errors') or ['see QA report'])}. Fix/re-export before approval.")
    stat = p.stat(); digest = sha256_file(p)
    # store current fingerprint
    ex("UPDATE exports SET size_bytes=?, sha256=?, mtime_ns=? WHERE id=?", (stat.st_size, digest, stat.st_mtime_ns, export_id))
    ex("INSERT INTO approvals(clip_id,export_id,decision,note,approved_render_hash,approved_render_mtime_ns,created_at) VALUES (?,?,?,?,?,?,?)",
       (clip_id, export_id, "approved", note, digest, stat.st_mtime_ns, now()))
    ex("UPDATE clips SET status=? WHERE id=?", ("approved", clip_id))
    return {"ok": True, "status": "approved", "qa_summary": qa_report.get("summary")}

@router.post("/api/clips/{clip_id}/reject")
def reject_clip(clip_id: int, request: Request, note: str = Form("")):
    user = get_current_user(request)
    clip = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(clip, user, "Clip")
    ex("INSERT INTO approvals(clip_id,export_id,decision,note,approved_render_hash,approved_render_mtime_ns,created_at) VALUES (?,?,?,?,?,?,?)",
       (clip_id, None, "rejected", note, None, None, now()))
    ex("UPDATE clips SET status=? WHERE id=?", ("rejected", clip_id))
    return {"ok": True, "status": "rejected"}

@router.get("/api/clips/{clip_id}/approval-status")
def approval_status(clip_id: int, request: Request):
    user = get_current_user(request)
    clip = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(clip, user, "Clip")
    inv = _check_invalidation(clip)
    last = q1("SELECT * FROM approvals WHERE clip_id=? ORDER BY id DESC LIMIT 1", (clip_id,))
    return {"clip_id": clip_id, "status": (q1("SELECT status FROM clips WHERE id=?", (clip_id,)) or {}).get("status"), "last_approval": last, "invalidation": inv}

@router.post("/api/exports/{export_id}/qa")
def qa_export(export_id: int, request: Request, aspect: str = Form("9:16")):
    user = get_current_user(request)
    exp = q1("SELECT * FROM exports WHERE id=?", (export_id,))
    if not exp: raise HTTPException(404, "Export not found")
    clip = q1("SELECT * FROM clips WHERE id=?", (exp.get('clip_id'),))
    assert_owner(clip, user, "Export")
    clip = q1("SELECT * FROM clips WHERE id=?", (exp["clip_id"],))
    expected = {"duration_s": float(clip.get("duration_s") or 0) if clip else None, "aspect": aspect}
    report = analyze_export(Path(exp["path"]), expected=expected)
    # persist report next to export
    rp = Path(exp["path"]).with_suffix('.qa.json')
    rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    return report

@router.get("/api/exports/{export_id}/qa")
def get_qa_export(export_id: int, request: Request):
    user = get_current_user(request)
    exp = q1("SELECT * FROM exports WHERE id=?", (export_id,))
    if not exp: raise HTTPException(404, "Export not found")
    clip = q1("SELECT * FROM clips WHERE id=?", (exp.get('clip_id'),))
    assert_owner(clip, user, "Export")
    rp = Path(exp["path"]).with_suffix('.qa.json')
    if not rp.exists():
        return {"ok": None, "summary": "NOT RUN", "message": "No QA report yet. Run QA check before approval."}
    return json.loads(rp.read_text(encoding='utf-8'))

