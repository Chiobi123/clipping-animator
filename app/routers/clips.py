from __future__ import annotations
import os
from pathlib import Path
from fastapi import APIRouter, HTTPException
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

