from __future__ import annotations
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from .db import init_db
from .services.jobs import recover_stale_jobs, kick
from .services.storage import storage_root
from .routers import videos, jobs, clips, approvals, system

ROOT = Path(__file__).resolve().parents[1]

app = FastAPI(title="AI Video Clipping System", version="0.1.0-m1")

@app.on_event("startup")
def _startup():
    storage_root()
    init_db()
    recover_stale_jobs()
    kick()

app.include_router(system.router)
app.include_router(videos.router)
app.include_router(jobs.router)
app.include_router(clips.router)
app.include_router(approvals.router)

# serve frontend
FRONTEND = ROOT / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")

@app.get("/")
def index():
    return FileResponse(str(FRONTEND / "index.html"))
