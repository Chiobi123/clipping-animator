from __future__ import annotations
from fastapi import APIRouter, HTTPException
from ..db import q, q1
from ..services.jobs import cancel_job, enqueue_video_job

router = APIRouter()

@router.get("/api/jobs")
def list_jobs():
    return q("""SELECT j.*, v.filename as video_filename FROM jobs j
                LEFT JOIN videos v ON v.id=j.video_id ORDER BY j.id DESC LIMIT 200""")

@router.get("/api/jobs/{job_id}")
def get_job(job_id: int):
    j = q1("""SELECT j.*, v.filename as video_filename FROM jobs j
              LEFT JOIN videos v ON v.id=j.video_id WHERE j.id=?""", (job_id,))
    if not j: raise HTTPException(404, "Job not found")
    j["logs"] = q("SELECT * FROM logs WHERE job_id=? ORDER BY id DESC LIMIT 200", (job_id,))
    return j

@router.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: int):
    ok = cancel_job(job_id)
    if not ok: raise HTTPException(400, "Job cannot be cancelled (not queued/running)")
    return {"ok": True}

@router.post("/api/videos/{video_id}/process")
def process_video(video_id: int, preference: str = "general"):
    v = q1("SELECT * FROM videos WHERE id=?", (video_id,))
    if not v: raise HTTPException(404, "Video not found")
    job_id = enqueue_video_job(video_id, preference=preference)
    return {"job_id": job_id, "preference": preference}

@router.get("/api/logs")
def logs(job_id: int | None = None):
    if job_id:
        return q("SELECT * FROM logs WHERE job_id=? ORDER BY id DESC LIMIT 500", (job_id,))
    return q("SELECT * FROM logs ORDER BY id DESC LIMIT 500")
