from __future__ import annotations
import os
from pathlib import Path
from fastapi import APIRouter, HTTPException, Form
import json
from fastapi.responses import FileResponse
from ..db import q, q1
from ..services.storage import storage_root, allowed_roots

router = APIRouter()

def _safe_file(path_str: str) -> Path:
    p = Path(path_str).resolve()
    if not any(str(p).lower().startswith(str(r).lower()) for r in allowed_roots()):
        raise HTTPException(403, "Access denied")
    if not p.exists() or not p.is_file():
        raise HTTPException(404, "File not found")
    return p

@router.get("/api/clips")
def list_clips():
    return q("""SELECT c.*, v.filename as video_filename,
                (SELECT decision FROM approvals a WHERE a.clip_id=c.id ORDER BY a.id DESC LIMIT 1) as approval_status
                FROM clips c LEFT JOIN videos v ON v.id=c.video_id ORDER BY c.id DESC""")

@router.get("/api/clips/{clip_id}")
def get_clip(clip_id: int):
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    if not c: raise HTTPException(404, "Clip not found")
    c["video"] = q1("SELECT * FROM videos WHERE id=?", (c["video_id"],))
    c["exports"] = q("SELECT * FROM exports WHERE clip_id=? ORDER BY id DESC", (clip_id,))
    c["approvals"] = q("SELECT * FROM approvals WHERE clip_id=? ORDER BY id DESC", (clip_id,))
    return c

@router.get("/api/clips/{clip_id}/preview")
def preview_clip(clip_id: int):
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    if not c or not c.get("preview_path"):
        raise HTTPException(404, "Preview not found")
    p = _safe_file(c["preview_path"])
    return FileResponse(str(p), media_type="video/mp4", filename=p.name)

@router.get("/api/clips/{clip_id}/download-source")
def download_source_clip(clip_id: int):
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    if not c: raise HTTPException(404, "Clip not found")
    # source clip is in same dir as preview named clip_source.mp4
    preview = Path(c.get("preview_path") or "")
    src = preview.parent / "clip_source.mp4"
    if not src.exists():
        raise HTTPException(404, "Source clip not found")
    p = _safe_file(str(src))
    return FileResponse(str(p), media_type="video/mp4", filename=f"clip_{clip_id}_source.mp4")

@router.get("/api/exports/{export_id}/file")
def export_file(export_id: int):
    e = q1("SELECT * FROM exports WHERE id=?", (export_id,))
    if not e: raise HTTPException(404, "Export not found")
    p = _safe_file(e["path"])
    return FileResponse(str(p), filename=p.name)

@router.get("/api/files")
def serve_file(path: str):
    # serve only within storage
    p = _safe_file(path)
    return FileResponse(str(p))

@router.get("/api/clips/{clip_id}/handoff")
def clip_handoff(clip_id: int):
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    if not c: raise HTTPException(404, "Clip not found")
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
    }

@router.post("/api/clips/{clip_id}/rerender")
def rerender_clip(clip_id: int, start_s: float = Form(...), end_s: float = Form(...)):
    # Re-render one clip with adjusted boundaries (no full re-analysis).
    from ..pipeline.ffmpeg import ffprobe_info, cut_clip, make_preview
    from ..pipeline.subtitles import build_cues, write_srt
    from ..pipeline.handoff import make_handoff_package
    from ..db import ex
    c = q1("SELECT * FROM clips WHERE id=?", (clip_id,))
    if not c: raise HTTPException(404, "Clip not found")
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
    cut_clip(src, clip_path, start_s, end_s, aspect="source")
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
    ex("UPDATE clips SET start_s=?,end_s=?,duration_s=?,preview_path=?,srt_path=?,handoff_dir=?,meta_json=?,status=? WHERE id=?",
       (start_s,end_s,round(end_s-start_s,3),str(preview_path),str(clip_srt),str(handoff_dir),json.dumps(meta,ensure_ascii=False),"generated", clip_id))
    return {"ok": True, "clip_id": clip_id, "start_s": start_s, "end_s": end_s, "duration_s": round(end_s-start_s,3), "handoff_dir": str(handoff_dir)}

