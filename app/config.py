from __future__ import annotations
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _load_dotenv():
    env = ROOT / "configuration" / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        os.environ.setdefault(k, v)

_load_dotenv()

# Optional model cache location (do not force-move existing cache)
if os.getenv("HF_HOME"):
    os.environ["HF_HOME"] = os.getenv("HF_HOME", "")
if os.getenv("HUGGINGFACE_HUB_CACHE"):
    os.environ["HUGGINGFACE_HUB_CACHE"] = os.getenv("HUGGINGFACE_HUB_CACHE", "")

def _resolve_storage_root() -> Path:
    # Precedence: CLIP_STORAGE_ROOT > STORAGE_ROOT (legacy) > project default
    v = os.getenv("CLIP_STORAGE_ROOT") or os.getenv("STORAGE_ROOT") or str(ROOT / "storage")
    return Path(v).expanduser().resolve()

class Settings:
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8765"))
    storage_root: Path = _resolve_storage_root()
    db_path: Path = Path(os.getenv("DB_PATH", str(ROOT / "database" / "app.db"))).resolve()
    whisper_model: str = os.getenv("WHISPER_MODEL", "small")
    whisper_device: str = os.getenv("WHISPER_DEVICE", "cpu")
    whisper_compute_type: str = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
    # AI provider abstraction (local-first; no paid provider required)
    ai_transcribe_provider: str = os.getenv("AI_TRANSCRIBE_PROVIDER", "local_whisper")  # local_whisper|none
    ai_llm_provider: str = os.getenv("AI_LLM_PROVIDER", "ollama_optional")  # ollama_optional|none
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
    n8n_base_url: str = os.getenv("N8N_BASE_URL", "http://127.0.0.1:5678")
    min_free_gb_real: float = float(os.getenv("MIN_FREE_GB_REAL", "30"))  # DO NOT lower to force real-video processing
    min_free_gb_warn: float = float(os.getenv("MIN_FREE_GB_WARN", "40"))
    max_clip_seconds: int = int(os.getenv("MAX_CLIP_SECONDS", "90"))
    min_clip_seconds: int = int(os.getenv("MIN_CLIP_SECONDS", "15"))
    target_clip_seconds: int = int(os.getenv("TARGET_CLIP_SECONDS", "35"))
    hf_home: str = os.getenv("HF_HOME", "")  # optional; leave unset to use existing cache

settings = Settings()
