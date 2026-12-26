from __future__ import annotations
import shutil, os, subprocess, json
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Request
from ..db import q, q1, ex, now, log
from ..services.storage import sub, safe_name, has_space_for_real_job, disk_info
from ..pipeline.ffmpeg import ffprobe_info, make_synthetic_video
from ..services.jobs import enqueue_video_job
from ..services.auth import get_current_user, owner_where, assert_owner

router = APIRouter()

@router.get("/api/videos")
def list_videos(request: Request):
    user = get_current_user(request)
    where, args = owner_where(user)
    return q(f"SELECT * FROM videos WHERE {where} ORDER BY id DESC", args)

@router.get("/api/videos/{video_id}")
def get_video(video_id: int, request: Request):
    user = get_current_user(request)
    v = q1("SELECT * FROM videos WHERE id=?", (video_id,))
    assert_owner(v, user, "Video")
    v["clips"] = q("SELECT * FROM clips WHERE video_id=? ORDER BY idx ASC", (video_id,))
    v["jobs"] = q("SELECT * FROM jobs WHERE video_id=? ORDER BY id DESC", (video_id,))
    v["transcripts"] = q("SELECT * FROM transcripts WHERE video_id=? ORDER BY id DESC", (video_id,))
    return v

@router.post("/api/videos/upload")
async def upload_video(request: Request, file: UploadFile = File(...), auto_process: bool = Form(True), preference: str = Form('general')):
    ok, msg = has_space_for_real_job()
    if not ok:
        raise HTTPException(400, msg)
    name = safe_name(file.filename or "upload.mp4")
    allowed_ext = {'.mp4','.mov','.mkv','.webm','.avi','.m4v'}
    if Path(name).suffix.lower() not in allowed_ext:
        raise HTTPException(400, "Unsupported video type")
    dest = sub("originals") / f"{int(__import__('time').time())}_{name}"
    max_bytes = 2 * 1024 * 1024 * 1024  # 2GB safety cap
    size = 0
    with open(dest, "wb") as f:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk: break
            size += len(chunk)
            if size > max_bytes:
                f.close(); dest.unlink(missing_ok=True)
                raise HTTPException(400, "File too large")
            f.write(chunk)
    info = {}
    try:
        info = ffprobe_info(dest)
    except Exception as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, f"Invalid video file: {e}")
    user = get_current_user(request)
    vid = ex("""INSERT INTO videos(filename,source_path,source_type,duration_s,width,height,fps,codec,size_bytes,status,created_at,meta_json,owner_user_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (name, str(dest), "upload", info.get("duration_s"), info.get("width"), info.get("height"), info.get("fps"), info.get("vcodec"), info.get("size_bytes"), "new", now(), json.dumps(info.get("raw")), user.get('id')))
    job_id = enqueue_video_job(vid, preference=preference) if auto_process else None
    return {"video_id": vid, "job_id": job_id, "storage": msg}

@router.post("/api/videos/local")
def ingest_local(request: Request, path: str = Form(...), auto_process: bool = Form(True), preference: str = Form('general')):
    ok, msg = has_space_for_real_job()
    if not ok:
        raise HTTPException(400, msg)
    src = Path(path)
    if not src.exists() or not src.is_file():
        raise HTTPException(400, "Local file not found")
    # copy into storage (never edit original)
    name = safe_name(src.name)
    dest = sub("originals") / f"{int(__import__('time').time())}_{name}"
    shutil.copy2(src, dest)
    try:
        info = ffprobe_info(dest)
    except Exception as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, f"Invalid video file: {e}")
    user = get_current_user(request)
    vid = ex("""INSERT INTO videos(filename,source_path,source_type,duration_s,width,height,fps,codec,size_bytes,status,created_at,meta_json,owner_user_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (name, str(dest), "local", info.get("duration_s"), info.get("width"), info.get("height"), info.get("fps"), info.get("vcodec"), info.get("size_bytes"), "new", now(), json.dumps(info.get("raw")), user.get('id')))
    job_id = enqueue_video_job(vid, preference=preference) if auto_process else None
    return {"video_id": vid, "job_id": job_id, "storage": msg}

@router.post("/api/videos/url")
def ingest_url(request: Request, url: str = Form(...), auto_process: bool = Form(True), preference: str = Form('general')):
    ok, msg = has_space_for_real_job()
    if not ok:
        raise HTTPException(400, msg)
    # use yt-dlp (already installed). No publishing; download only.
    out_tpl = str(sub("originals") / f"{int(__import__('time').time())}_%(title).80s_%(id)s.%(ext)s")
    cmd = ["yt-dlp", "-f", "mp4/best", "-o", out_tpl, "--no-playlist", "--print", "after_move:filepath", url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise HTTPException(400, f"yt-dlp failed: {(r.stderr or r.stdout)[-500:]}")
    # last line should be filepath
    lines = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    path = Path(lines[-1]) if lines else None
    if not path or not path.exists():
        # try to find newest file
        files = sorted(sub("originals").glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
        path = files[0] if files else None
    if not path or not path.exists():
        raise HTTPException(400, "Download completed but file not found")
    name = safe_name(path.name)
    try:
        info = ffprobe_info(path)
    except Exception as e:
        raise HTTPException(400, f"Downloaded file invalid: {e}")
    user = get_current_user(request)
    vid = ex("""INSERT INTO videos(filename,source_path,source_type,duration_s,width,height,fps,codec,size_bytes,status,created_at,meta_json,owner_user_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (name, str(path), "url", info.get("duration_s"), info.get("width"), info.get("height"), info.get("fps"), info.get("vcodec"), info.get("size_bytes"), "new", now(), json.dumps(info.get("raw")), user.get('id')))
    job_id = enqueue_video_job(vid, preference=preference) if auto_process else None
    return {"video_id": vid, "job_id": job_id, "storage": msg, "file": str(path)}

@router.post("/api/videos/synthetic")
def create_synthetic(request: Request, duration: int = Form(24), auto_process: bool = Form(True), preference: str = Form('general')):
    # synthetic is allowed even on low disk (small file) but we still warn
    ok, msg = has_space_for_real_job()
    name = f"synthetic_demo_{int(__import__('time').time())}.mp4"
    dest = sub("originals") / name
    try:
        make_synthetic_video(dest, duration=duration)
        info = ffprobe_info(dest)
    except Exception as e:
        raise HTTPException(500, f"Synthetic generation failed: {e}")
    user = get_current_user(request)
    vid = ex("""INSERT INTO videos(filename,source_path,source_type,duration_s,width,height,fps,codec,size_bytes,status,created_at,meta_json,owner_user_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (name, str(dest), "synthetic", info.get("duration_s"), info.get("width"), info.get("height"), info.get("fps"), info.get("vcodec"), info.get("size_bytes"), "new", now(), json.dumps(info.get("raw")), user.get('id')))
    job_id = enqueue_video_job(vid, preference=preference) if auto_process else None
    return {"video_id": vid, "job_id": job_id, "storage": msg, "note": "Synthetic test video (no real footage).", "preference": preference}
