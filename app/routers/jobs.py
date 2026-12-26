from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request
from ..db import q, q1
from ..services.jobs import cancel_job, enqueue_video_job
from ..services.auth import get_current_user, owner_where, assert_owner

router = APIRouter()

@router.get("/api/jobs")
def list_jobs(request: Request):
    user = get_current_user(request)
    where, args = owner_where(user, 'j')
    return q(f"""SELECT j.*, v.filename as video_filename FROM jobs j
                LEFT JOIN videos v ON v.id=j.video_id WHERE {where} ORDER BY j.id DESC LIMIT 200""", args)

@router.get("/api/jobs/{job_id}")
def get_job(job_id: int, request: Request):
    user = get_current_user(request)
    j = q1("""SELECT j.*, v.filename as video_filename FROM jobs j
              LEFT JOIN videos v ON v.id=j.video_id WHERE j.id=?""", (job_id,))
    assert_owner(j, user, "Job")
    j["logs"] = q("SELECT * FROM logs WHERE job_id=? ORDER BY id DESC LIMIT 200", (job_id,))
    return j

@router.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: int, request: Request):
    user = get_current_user(request)
    j = q1("SELECT * FROM jobs WHERE id=?", (job_id,))
    assert_owner(j, user, "Job")
    ok = cancel_job(job_id)
    if not ok: raise HTTPException(400, "Job cannot be cancelled (not queued/running)")
    return {"ok": True}

@router.post("/api/videos/{video_id}/process")
def process_video(video_id: int, request: Request, preference: str = "general"):
    user = get_current_user(request)
    v = q1("SELECT * FROM videos WHERE id=?", (video_id,))
    assert_owner(v, user, "Video")
    job_id = enqueue_video_job(video_id, preference=preference)
    return {"job_id": job_id, "preference": preference}

@router.get("/api/logs")
def logs(request: Request, job_id: int | None = None):
    user = get_current_user(request)
    if job_id:
        j = q1("SELECT * FROM jobs WHERE id=?", (job_id,))
        assert_owner(j, user, "Job")
        return q("SELECT * FROM logs WHERE job_id=? ORDER BY id DESC LIMIT 500", (job_id,))
    # only logs for owned jobs
    where, args = owner_where(user, 'j')
    return q(f"""SELECT l.* FROM logs l JOIN jobs j ON j.id=l.job_id WHERE {where} ORDER BY l.id DESC LIMIT 500""", args)
