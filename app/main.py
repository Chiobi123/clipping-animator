from __future__ import annotations
import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from .db import init_db
from .services.jobs import recover_stale_jobs, kick
from .services.storage import storage_root
from .routers import videos, jobs, clips, approvals, system

ROOT = Path(__file__).resolve().parents[1]

app = FastAPI(title="AI Video Clipping System", version="0.1.0-m1")

# CORS: local-only by default. Set CORS_ORIGINS (comma-separated) only for an approved secure setup.
_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://127.0.0.1:8765,http://localhost:8765").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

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

# compatibility for relative asset paths (Netlify/static publish uses ./styles.css etc.)
@app.get("/styles.css")
def styles():
    return FileResponse(str(FRONTEND / "styles.css"))

@app.get("/app.js")
def app_js():
    return FileResponse(str(FRONTEND / "app.js"))

@app.get("/config.js")
def config_js():
    return FileResponse(str(FRONTEND / "config.js"))
