from __future__ import annotations
import os
from pathlib import Path
import shutil
from fastapi import APIRouter, HTTPException, Form, Request
import json
from fastapi.responses import FileResponse
from ..db import q, q1
from ..services.storage import storage_root, allowed_roots
from ..services.auth import get_current_user, owner_where, assert_owner

router = APIRouter()

def _safe_file(path_str: str) -> Path:
    p = Path(path_str).resolve()
    if not any(str(p).lower().startswith(str(r).lower()) for r in allowed_roots()):
        raise HTTPException(403, "Access denied")
    if not p.exists() or not p.is_file():
        raise HTTPException(404, "File not found")
    return p

@router.get("/api/clips")
def list_clips(request: Request):
    user = get_current_user(request)
    where, args = owner_where(user, 'c')
    return q(f"""SELECT c.*, v.filename as video_filename,
                (SELECT decision FROM approvals a WHERE a.clip_id=c.id ORDER BY a.id DESC LIMIT 1) as approval_status
                FROM clips c LEFT JOIN videos v ON v.id=c.video_id WHERE {where} ORDER BY c.id DESC""", args)

@router.get("/api/clips/{clip_id}")
def get_clip(clip_id: int, request: Request):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    c["video"] = q1("SELECT * FROM videos WHERE id=?", (c["video_id"],))
    c["exports"] = q("SELECT * FROM exports WHERE clip_id=? ORDER BY id DESC", (clip_id,))
    c["approvals"] = q("SELECT * FROM approvals WHERE clip_id=? ORDER BY id DESC", (clip_id,))
    return c

@router.get("/api/clips/{clip_id}/preview")
def preview_clip(clip_id: int, request: Request):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    if not c.get("preview_path"):
        raise HTTPException(404, "Preview not found")
    p = _safe_file(c["preview_path"])
    return FileResponse(str(p), media_type="video/mp4", filename=p.name)

@router.get("/api/clips/{clip_id}/download-source")
def download_source_clip(clip_id: int, request: Request):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    # source clip is in same dir as preview named clip_source.mp4
    preview = Path(c.get("preview_path") or "")
    src = preview.parent / "clip_source.mp4"
    if not src.exists():
        raise HTTPException(404, "Source clip not found")
    p = _safe_file(str(src))
    return FileResponse(str(p), media_type="video/mp4", filename=f"clip_{clip_id}_source.mp4")

@router.get("/api/exports/{export_id}/file")
def export_file(export_id: int, request: Request):
    user = get_current_user(request)
    e = q1("SELECT * FROM exports WHERE id=?", (export_id,))
    if not e: raise HTTPException(404, "Export not found")
    clip = q1("SELECT * FROM clips WHERE id=?", (e.get('clip_id'),))
    assert_owner(clip, user, "Export")
    p = _safe_file(e["path"])
    return FileResponse(str(p), filename=p.name)

@router.get("/api/files")
def serve_file(path: str, request: Request):
    user = get_current_user(request)
    # When auth is enabled, generic file serving is disabled to prevent cross-user access.
    if user and user.get('id') is not None:
        raise HTTPException(403, "Generic file access disabled in authenticated mode")
    p = _safe_file(path)
    return FileResponse(str(p))

@router.get("/api/clips/{clip_id}/handoff")
def clip_handoff(clip_id: int, request: Request):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    hd = Path(c.get("handoff_dir") or "")
    if not str(hd) or not hd.exists():
        raise HTTPException(404, "Handoff not found")
    # ensure inside allowed roots
    _safe_file(str(hd / "metadata.json")) if (hd/"metadata.json").exists() else None
    def read(name):
        p = hd / name
        if p.exists():
            try:
                if p.suffix.lower()=='.json': return json.loads(p.read_text(encoding='utf-8'))
                return p.read_text(encoding='utf-8')
            except Exception:
                return None
        return None
    return {
        "handoff_dir": str(hd),
        "files": sorted([p.name for p in hd.iterdir()]) if hd.exists() else [],
        "metadata": read("metadata.json"),
        "editing_recommendations": read("editing_recommendations.json"),
        "crop_recommendations": read("crop_recommendations.json"),
        "audio_analysis": read("audio_analysis.json"),
        "edit_instructions": read("edit_instructions.md"),
        "zip_url": f"/api/clips/{clip_id}/handoff.zip",
    }

@router.get("/api/clips/{clip_id}/handoff.zip")
def clip_handoff_zip(clip_id: int, request: Request):
    import io, zipfile
    from fastapi.responses import StreamingResponse
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    hd = Path(c.get("handoff_dir") or "")
    if not str(hd) or not hd.exists():
        raise HTTPException(404, "Handoff not found")
    _safe_file(str(hd / "metadata.json")) if (hd/"metadata.json").exists() else None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(hd.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(hd))
    buf.seek(0)
    name = f"clip_{clip_id}_handoff.zip"
    return StreamingResponse(buf, media_type='application/zip', headers={'Content-Disposition': f'attachment; filename=\"{name}\"'})

@router.post("/api/clips/{clip_id}/rerender")
def rerender_clip(clip_id: int, request: Request, start_s: float = Form(...), end_s: float = Form(...), aspect: str = Form("source")):
    # Re-render one clip with adjusted boundaries (no full re-analysis).
    from ..pipeline.ffmpeg import ffprobe_info, cut_clip, make_preview
    from ..pipeline.subtitles import build_cues, write_srt
    from ..pipeline.handoff import make_handoff_package
    from ..db import ex, now
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    v = q1("SELECT * FROM videos WHERE id=?", (c["video_id"],))
    if not v: raise HTTPException(404, "Video not found")
    src = Path(v["source_path"])
    if not src.exists(): raise HTTPException(400, "Source video missing")
    dur = float(v.get("duration_s") or ffprobe_info(src).get("duration_s") or 0)
    start_s = max(0.0, min(float(start_s), dur))
    end_s = max(start_s + 1.0, min(float(end_s), dur))
    if end_s - start_s > 180: raise HTTPException(400, "Clip too long (max 180s)")
    clip_dir = Path(c.get("preview_path") or "").parent
    if not str(clip_dir) or str(clip_dir) == '.':
        from ..services.storage import sub
        clip_dir = sub("generated_clips") / f"video_{v['id']}" / f"clip_{int(c.get('idx') or 1):02d}"
    clip_dir.mkdir(parents=True, exist_ok=True)
    clip_path = clip_dir / "clip_source.mp4"
    preview_path = clip_dir / "preview.mp4"
    aspect = aspect if aspect in ("source","9:16","1:1","16:9") else "source"
    cut_clip(src, clip_path, start_s, end_s, aspect=aspect)
    make_preview(clip_path, preview_path)
    for aspect, name in [("9:16","vertical_9x16.mp4"),("1:1","square_1x1.mp4"),("16:9","landscape_16x9.mp4")]:
        try: cut_clip(src, clip_dir / name, start_s, end_s, aspect=aspect)
        except Exception: pass
    segs = []
    tr = q1("SELECT * FROM transcripts WHERE video_id=? ORDER BY id DESC LIMIT 1", (v["id"],))
    if tr and tr.get("json_path") and Path(tr["json_path"]).exists():
        try:
            tdata = json.loads(Path(tr["json_path"]).read_text(encoding="utf-8"))
            segs = tdata.get("segments", [])
        except Exception: segs = []
    clip_segs = []
    for seg in segs:
        s = float(seg.get("start", 0)); e = float(seg.get("end", 0))
        if e < start_s or s > end_s: continue
        clip_segs.append({"start": max(0.0, s-start_s), "end": max(0.1, min(end_s,e)-start_s), "text": seg.get("text",""), "words": [
            {"start": max(0.0, float(w.get("start",0))-start_s), "end": max(0.05, float(w.get("end",0))-start_s), "word": w.get("word","")}
            for w in (seg.get("words") or []) if float(w.get("end",0)) >= start_s and float(w.get("start",0)) <= end_s
        ]})
    if not clip_segs:
        clip_segs = [{"start":0.0,"end":max(0.1,end_s-start_s),"text":(c.get("transcript_excerpt") or "Clip segment"),"words":[]}]
    cues = build_cues(clip_segs)
    clip_srt = clip_dir / "subtitles.srt"
    write_srt(cues, clip_srt)
    meta = {}
    try: meta = json.loads(c.get("meta_json") or "{}")
    except Exception: meta = {}
    meta.update({"start_s":start_s,"end_s":end_s,"duration_s":round(end_s-start_s,3),"adjusted":True})
    handoff_dir = make_handoff_package(clip_dir, {**c, **meta, "start_s":start_s, "end_s":end_s, "duration_s":round(end_s-start_s,3), "preview_path":str(preview_path)}, v, segs, visual=None, preference=(meta.get("preference") or "general"))
    # preserve previous media files (best-effort) before overwrite
    ver_no = int(c.get('version_no') or 1)
    archive = clip_dir / "versions" / f"v{ver_no}"
    try:
        if (clip_dir / "preview.mp4").exists() or (clip_dir / "subtitles.srt").exists():
            archive.mkdir(parents=True, exist_ok=True)
            for name in ["preview.mp4","clip_source.mp4","subtitles.srt","vertical_9x16.mp4","square_1x1.mp4","landscape_16x9.mp4"]:
                p = clip_dir / name
                if p.exists():
                    shutil.copy2(p, archive / name)
            # also snapshot handoff json/text files
            hd_old = Path(c.get('handoff_dir') or '')
            if hd_old.exists() and hd_old.is_dir():
                for p in hd_old.glob('*'):
                    if p.is_file() and p.suffix.lower() in ('.json','.md','.srt','.txt'):
                        shutil.copy2(p, archive / p.name)
    except Exception:
        pass
    meta["version_archive"] = str(archive) if archive.exists() else None
    meta["aspect"] = aspect
    ex("INSERT INTO clip_versions(clip_id,version_no,start_s,end_s,duration_s,preview_path,srt_path,handoff_dir,meta_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
       (clip_id, ver_no, c.get('start_s'), c.get('end_s'), c.get('duration_s'), str(archive / 'preview.mp4') if (archive / 'preview.mp4').exists() else c.get('preview_path'), str(archive / 'subtitles.srt') if (archive / 'subtitles.srt').exists() else c.get('srt_path'), c.get('handoff_dir'), c.get('meta_json'), now()))
    ex("UPDATE clips SET start_s=?,end_s=?,duration_s=?,preview_path=?,srt_path=?,handoff_dir=?,meta_json=?,status=?,version_no=? WHERE id=?",
       (start_s,end_s,round(end_s-start_s,3),str(preview_path),str(clip_srt),str(handoff_dir),json.dumps(meta,ensure_ascii=False),"generated", ver_no+1, clip_id))
    return {"ok": True, "clip_id": clip_id, "start_s": start_s, "end_s": end_s, "duration_s": round(end_s-start_s,3), "handoff_dir": str(handoff_dir), "version_no": ver_no+1}

@router.get("/api/clips/{clip_id}/versions")
def clip_versions(clip_id: int, request: Request):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    return q("SELECT * FROM clip_versions WHERE clip_id=? ORDER BY version_no DESC, id DESC", (clip_id,))

@router.get("/api/clips/{clip_id}/subtitles")
def get_subtitles(clip_id: int, request: Request):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    srt = Path(c.get("srt_path") or "")
    if not c.get("srt_path") or not srt.exists():
        raise HTTPException(404, "Subtitle file not found")
    return {"clip_id": clip_id, "path": str(srt), "content": srt.read_text(encoding="utf-8", errors="ignore")}

@router.post("/api/clips/{clip_id}/subtitles")
def update_subtitles(clip_id: int, request: Request, content: str = Form(...)):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    srt = Path(c.get("srt_path") or "")
    if not str(srt): raise HTTPException(400, "No subtitle file")
    # basic validation: must contain time arrows and not be empty
    if "-->" not in content:
        raise HTTPException(400, "Invalid SRT content")
    srt.parent.mkdir(parents=True, exist_ok=True)
    srt.write_text(content, encoding="utf-8")
    # also copy to handoff if exists
    hd = Path(c.get("handoff_dir") or "")
    if hd.exists():
        (hd / "subtitles.srt").write_text(content, encoding="utf-8")
    return {"ok": True}

@router.post("/api/clips/{clip_id}/versions/{version_id}/restore")
def restore_version(clip_id: int, version_id: int, request: Request):
    user = get_current_user(request)
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    assert_owner(c, user, "Clip")
    v = q1("SELECT * FROM clip_versions WHERE id=? AND clip_id=?", (version_id, clip_id))
    if not v: raise HTTPException(404, "Version not found")
    # restore boundaries by rerendering from saved version
    return rerender_clip(clip_id, request, start_s=float(v['start_s']), end_s=float(v['end_s']))

