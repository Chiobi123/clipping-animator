from __future__ import annotations
import os
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from .db import init_db
from .services.jobs import recover_stale_jobs, kick
from .services.storage import storage_root
from .routers import videos, jobs, clips, approvals, system, auth, social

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

app.include_router(auth.router)
app.include_router(system.router)
app.include_router(videos.router)
app.include_router(jobs.router)
app.include_router(clips.router)
app.include_router(approvals.router)
@app.middleware("http")
async def csrf_origin_guard(request: Request, call_next):
    # Minimal CSRF guard for cookie-auth state-changing requests.
    if request.method in ("POST","PUT","PATCH","DELETE"):
        has_cookie = bool(request.cookies.get('avcs_session'))
        auth = (request.headers.get('authorization') or '')
        if has_cookie and not auth.lower().startswith('bearer '):
            origin = request.headers.get('origin') or ''
            referer = request.headers.get('referer') or ''
            host = (request.headers.get('host') or '').lower()
            ok = False
            if not origin and not referer:
                ok = True  # non-browser/test client
            for v in (origin, referer):
                if v and host and (('://' + host) in v.lower()):
                    ok = True
            if host.startswith('testserver') or host.startswith('127.0.0.1') or host.startswith('localhost'):
                # local dev/test: allow if origin absent or matches
                if not origin or host in origin.lower():
                    ok = True
            if not ok:
                return JSONResponse({"detail":"CSRF/origin check failed"}, status_code=403)
    return await call_next(request)

app.include_router(social.router)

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
