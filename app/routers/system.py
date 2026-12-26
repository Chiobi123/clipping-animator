from __future__ import annotations
import shutil, os, ctypes, string, subprocess
from pathlib import Path
from fastapi import APIRouter, Request
from ..config import settings, ROOT
from ..db import q, q1
from ..services.storage import disk_info, storage_root, has_space_for_real_job
from ..services.auth import get_current_user, owner_where

router = APIRouter()

def _drives():
    drives = []
    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if bitmask & (1 << i):
                root = f"{letter}:\\"
                dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
                type_map = {0:'Unknown',1:'NoRoot',2:'Removable',3:'Fixed',4:'Network',5:'CD-ROM',6:'RAMDisk'}
                try:
                    total, used, free = shutil.disk_usage(root)
                except Exception:
                    total=used=free=0
                vol_name = ctypes.create_unicode_buffer(1024)
                fs_name = ctypes.create_unicode_buffer(1024)
                try:
                    ctypes.windll.kernel32.GetVolumeInformationW(ctypes.c_wchar_p(root), vol_name, 1024, None, None, None, fs_name, 1024)
                    vn, fs = vol_name.value, fs_name.value
                except Exception:
                    vn=fs=''
                drives.append({"drive": root, "type": type_map.get(dtype,str(dtype)), "volume": vn, "fs": fs,
                               "total_gb": round(total/(1024**3),2), "free_gb": round(free/(1024**3),2), "used_gb": round(used/(1024**3),2)})
    except Exception as e:
        drives.append({"error": str(e)})
    return drives

def _service_ok(url: str) -> dict:
    import urllib.request, json as _json
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            body = resp.read(200).decode('utf-8', errors='ignore')
            return {"ok": True, "status": resp.status, "body": body[:200]}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}

@router.get("/api/system/health")
def health():
    ok, msg = has_space_for_real_job()
    return {
        "status": "ok",
        "storage": disk_info(),
        "storage_check": {"ok": ok, "message": msg},
        "settings": {
            "storage_root": str(settings.storage_root),
            "db_path": str(settings.db_path),
            "whisper_model": settings.whisper_model,
            "whisper_device": settings.whisper_device,
            "whisper_compute_type": settings.whisper_compute_type,
            "ollama_base_url": settings.ollama_base_url,
            "ollama_model": settings.ollama_model,
            "n8n_base_url": settings.n8n_base_url,
            "min_free_gb_real": settings.min_free_gb_real,
        }
    }

@router.get("/api/system/storage")
def storage_status():
    ok, msg = has_space_for_real_job()
    return {"storage_root": str(storage_root()), "disk": disk_info(), "check": {"ok": ok, "message": msg}, "drives": _drives()}

@router.get("/api/system/services")
def services():
    # check ollama and n8n (optional)
    ollama = _service_ok(settings.ollama_base_url.rstrip('/') + '/api/tags')
    n8n = _service_ok(settings.n8n_base_url.rstrip('/') + '/healthz')
    # ffmpeg
    try:
        r = subprocess.run(["ffmpeg","-version"], capture_output=True, text=True, timeout=5)
        ffmpeg = {"ok": r.returncode == 0, "version": (r.stdout.splitlines()[0] if r.stdout else "")[:120]}
    except Exception as e:
        ffmpeg = {"ok": False, "error": str(e)[:120]}
    return {"ollama": ollama, "n8n": n8n, "ffmpeg": ffmpeg}

@router.get("/api/system/overview")
def overview(request: Request):
    user = get_current_user(request)
    wv, av = owner_where(user, 'videos')
    wj, aj = owner_where(user, 'jobs')
    wc, ac = owner_where(user, 'clips')
    return {
        "videos": q1(f"SELECT COUNT(*) as n FROM videos WHERE {wv}", av)["n"],
        "jobs": q1(f"SELECT COUNT(*) as n FROM jobs WHERE {wj}", aj)["n"],
        "jobs_running": q1(f"SELECT COUNT(*) as n FROM jobs WHERE {wj} AND status='running'", aj)["n"],
        "jobs_queued": q1(f"SELECT COUNT(*) as n FROM jobs WHERE {wj} AND status='queued'", aj)["n"],
        "clips": q1(f"SELECT COUNT(*) as n FROM clips WHERE {wc}", ac)["n"],
        "approved": q1(f"SELECT COUNT(*) as n FROM clips WHERE {wc} AND status='approved'", ac)["n"],
        "pending_review": q1(f"SELECT COUNT(*) as n FROM clips WHERE {wc} AND status IN ('generated','final_imported')", ac)["n"],
    }
