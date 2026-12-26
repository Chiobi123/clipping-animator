from __future__ import annotations
import os, shutil, hashlib
from pathlib import Path
from ..config import settings

SUBDIRS = ["originals", "transcripts", "analysed", "generated_clips", "approved", "published", "tmp", "models"]

def storage_root() -> Path:
    # allow override from DB setting later via config? keep env/config as source
    p = Path(settings.storage_root)
    p.mkdir(parents=True, exist_ok=True)
    for s in SUBDIRS:
        (p / s).mkdir(parents=True, exist_ok=True)
    return p

def sub(name: str) -> Path:
    p = storage_root() / name
    p.mkdir(parents=True, exist_ok=True)
    return p

def disk_info(path: Path | None = None) -> dict:
    p = path or storage_root()
    p.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(str(p))
    return {
        "path": str(p),
        "total_gb": round(usage.total / (1024**3), 2),
        "free_gb": round(usage.free / (1024**3), 2),
        "used_gb": round(usage.used / (1024**3), 2),
    }

def has_space_for_real_job() -> tuple[bool, str]:
    info = disk_info()
    free = info["free_gb"]
    if free < settings.min_free_gb_real:
        return False, (
            f"Real-video processing blocked: {free} GB free on storage drive (< {settings.min_free_gb_real} GB required). "
            f"Current storage root: {storage_root()}. "
            f"Free space or move storage to a larger drive by setting CLIP_STORAGE_ROOT, then restart. "
            f"Synthetic demo tests are still allowed."
        )
    if free < settings.min_free_gb_warn:
        return True, f"Warning: low free space ({free} GB). Recommended >= {settings.min_free_gb_warn} GB for real video work."
    return True, f"OK ({free} GB free)"

def safe_name(name: str) -> str:
    keep = [c for c in name if c.isalnum() or c in " ._-()"]
    out = "".join(keep).strip().strip(".") or "file"
    return out[:120]

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def allowed_roots() -> list[Path]:
    roots = [storage_root().resolve()]
    # backward compat: allow legacy locations so existing DB records remain accessible
    candidates = [
        (Path(__file__).resolve().parents[2] / "storage").resolve(),  # project default
        Path(r"C:\AI_VIDEO_CLIPPING_STORAGE").resolve(),              # previous recommended root
    ]
    for c in candidates:
        if c not in roots:
            roots.append(c)
    return roots

def resolve_inside_storage(path_str: str) -> Path:
    # Prevent path traversal: only allow paths under configured/legacy storage roots
    p = Path(path_str).resolve()
    for root in allowed_roots():
        if str(p).lower().startswith(str(root).lower()):
            return p
    raise ValueError("Path outside allowed storage roots")
