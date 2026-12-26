from __future__ import annotations
import threading, traceback
from ..db import q, q1, ex, exmany, now, log
from .pipeline import run_pipeline, Cancelled

_worker_lock = threading.Lock()
_worker_thread: threading.Thread | None = None

def recover_stale_jobs():
    stale = q("SELECT id FROM jobs WHERE status='running'")
    for j in stale:
        exmany("UPDATE jobs SET status='failed', finished_at=?, message=? WHERE id=?", (now(), "Interrupted (app restart). Please retry.", j["id"]))
        log(j["id"], "warn", "Marked stale running job as failed after restart")

def enqueue_video_job(video_id: int, preference: str = "general") -> int:
    owner = q1("SELECT owner_user_id FROM videos WHERE id=?", (video_id,))
    owner_id = owner.get('owner_user_id') if owner else None
    job_id = ex("INSERT INTO jobs(video_id,kind,status,progress,stage,message,cancel_requested,created_at,preference,owner_user_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (video_id, "pipeline", "queued", 0, "queued", f"Queued (preference={preference})", 0, now(), preference, owner_id))
    log(job_id, "info", f"Job queued (preference={preference})")
    kick()
    return job_id

def kick():
    global _worker_thread
    with _worker_lock:
        if _worker_thread and _worker_thread.is_alive():
            return
        _worker_thread = threading.Thread(target=_loop, daemon=True, name="job-worker")
        _worker_thread.start()

def _loop():
    while True:
        job = q1("SELECT * FROM jobs WHERE status='queued' ORDER BY id ASC LIMIT 1")
        if not job:
            return
        job_id = job["id"]
        try:
            run_pipeline(job_id)
        except Cancelled as e:
            exmany("UPDATE jobs SET status='cancelled', finished_at=?, message=? WHERE id=?", (now(), str(e), job_id))
            exmany("UPDATE videos SET status=? WHERE id=?", ("cancelled", job["video_id"]))
            log(job_id, "warn", f"Job cancelled: {e}")
        except Exception as e:
            tb = traceback.format_exc()[-2000:]
            exmany("UPDATE jobs SET status='failed', finished_at=?, message=? WHERE id=?", (now(), str(e)[:500], job_id))
            exmany("UPDATE videos SET status=? WHERE id=?", ("failed", job["video_id"]))
            log(job_id, "error", f"Job failed: {e}\n{tb}")

def cancel_job(job_id: int) -> bool:
    job = q1("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not job: return False
    if job["status"] == "queued":
        exmany("UPDATE jobs SET status='cancelled', finished_at=?, cancel_requested=1, message=? WHERE id=?", (now(), "Cancelled before start", job_id))
        log(job_id, "warn", "Cancelled queued job")
        return True
    if job["status"] == "running":
        exmany("UPDATE jobs SET cancel_requested=1, message=? WHERE id=?", ("Cancel requested...", job_id))
        log(job_id, "warn", "Cancel requested for running job")
        return True
    return False
