# Environment Audit

**Date:** 2026-12-26  
**Scope:** Read-only inspection + safe dependency installs (no existing data/config modified)  
**Machine:** HP EliteBook x360 1030 G2 (Windows 11 Pro)

## 1) Operating System & Hardware

| Item | Value |
|---|---|
| OS | Microsoft Windows 11 Pro (10.0.22621, build 22621), 64-bit |
| CPU | Intel(R) Core(TM) i5-7300U @ 2.60GHz (2 cores, 4 logical processors, max ~2.71 GHz) |
| RAM | 16 GB (15.9 GB detected) |
| GPU | Intel(R) HD Graphics 620 (integrated, ~1 GB shared adapter RAM reported; no dedicated VRAM) |
| GPU driver | 31.0.101.2135 |
| CUDA / NVIDIA | Not present (`nvidia-smi` not found). No CUDA acceleration available. |
| Disk (C:) | ~476 GB total, ~26 GB free (tight for video workloads) |
| PowerShell | 5.1.22621.4249 |

### Hardware verdict (local AI video processing)
- **Feasible for light/medium workloads, with limits.** 16 GB RAM is workable. 2C/4T CPU will process video but slowly for long sources.
- **No GPU acceleration**: transcription and AI inference run CPU-only. Expect slower-than-realtime Faster-Whisper on larger models; use `small`/`base` or `int8` CPU models.
- **Disk is the main constraint (~26 GB free).** Raw video + intermediates fill this quickly. Use an external drive or clean space before real projects.
- **Ollama is already running** but constrained to small models (qwen3:4b / llama3.2:3b) — fine for titles/descriptions/hashtags, not for heavy video understanding.

## 2) Component Audit

| Component | Installed | Working | Version | Action |
|---|---|---|---|---|
| Windows 11 Pro | Yes | Yes | 10.0.22621 (22621) | Keep |
| PowerShell | Yes | Yes | 5.1.22621.4249 | Keep |
| Python | Yes | Yes | 3.12.10 (`pip 25.0.1`) | Keep |
| Node.js | Yes | Yes | v24.18.0 | Keep |
| npm | Yes | Yes | 11.16.0 | Keep |
| Git | Yes | Yes | 2.55.0.windows.5 | Keep |
| GitHub CLI (`gh`) | No | No | - | Install later (only if GitHub publishing/workflow needed) |
| Docker Desktop/Engine | Yes | Yes | 29.9.2 | Keep |
| Docker Compose | Yes | Yes | v5.6.1 | Keep |
| n8n (Docker container) | Yes | Yes (healthy, /healthz=200) | 2.46.6 (container `n8n`) | Keep (do not touch) |
| n8n (global CLI) | No | No | - | Not needed (containerized n8n is running) |
| FFmpeg | Yes | Yes (encode test passed) | 9.1-full_build (gyan.dev) | Keep |
| FFprobe | Yes | Yes (inspect test passed) | 9.1-full_build (gyan.dev) | Keep |
| yt-dlp | Yes | Yes | 2026.12.12 | Keep |
| Ollama (Docker container) | Yes | Yes (API responds, models listed) | 0.40.15 | Keep (do not touch) |
| Ollama models | Yes | Yes | `qwen3:4b-nothink`, `qwen3:4b`, `llama3.2:3b` | Keep |
| PostgreSQL (image) | Image only | N/A (no container) | `postgres:16-alpine` image present | Keep image; run container only when needed |
| PostgreSQL (running) | No | No | - | Defer until persistent app data needed |
| Redis | No | No | - | Defer until concurrency/queueing needed |
| faster-whisper (Python) | Yes (installed this audit) | Yes (import OK) | 1.2.1 | Keep |
| ctranslate2 | Yes (dep, this audit) | Yes | 4.9.5 | Keep |
| OpenCV (`cv2`, headless) | Yes (installed this audit) | Yes (import OK) | 5.1.0 | Keep |
| PySceneDetect | Yes (installed this audit) | Yes (synthetic-video test OK) | 0.7.4 | Keep |
| OpenAI Whisper (`whisper`) | No | No | - | Not needed (faster-whisper preferred) |
| MoviePy | No | No | - | Defer (FFmpeg + OpenCV cover MVP) |
| PyTorch (`torch`) | Yes | Yes (installed) | 2.15.0 | Keep (already present) |
| Torchaudio | Yes | Yes (installed) | 2.11.1 | Keep |
| onnxruntime | Yes | Yes (installed) | 1.32.0 | Keep |
| ImageMagick | No | No | - | Not needed now (FFmpeg covers) |
| Zapier | No | No | - | Not needed (n8n covers orchestration) |

## 3) Existing Docker State (NOT modified)

**Compose project (running):** `10_docker_projects` — `C:\Users\pc\Desktop\PERSONAL PROJECTS ON WEB SEV AND AI AGENTIC ENGINEERING\automations\AUTOMATION_ENGINEERING\10_Docker_Projects\docker-compose.yml`

| Container | Image | Status | Ports (localhost) |
|---|---|---|---|
| n8n | n8nio/n8n:latest | Up 45 hours | 127.0.0.1:5678->5678 |
| chatui | nginx:alpine | Up 45 hours | 127.0.0.1:8090->80 |
| ollama | ollama/ollama:0.40.15 | Up 45 hours | 127.0.0.1:11434->11434 |
| node-red | nodered/node-red:latest | Up 45 hours (healthy) | 127.0.0.1:1880->1880 |
| mosquitto | eclipse-mosquitto:latest | Up 45 hours | 127.0.0.1:1883->1883 |

**Volumes (untouched):** `10_docker_projects_mosquitto_data`, `10_docker_projects_ollama_data`, `3415c32bb612529c...`  
**Images present:** postgres:16-alpine, ollama/ollama:0.40.15, nginx:alpine, alpine, n8nio/n8n:latest, nodered/node-red:latest, eclipse-mosquitto:latest.

## 4) Python Environment (relevant packages)

- Python 3.12.10 at `C:\Users\pc\AppData\Local\Programs\Python\Python312\python.exe` (also 3.9 present).
- Key existing: numpy 2.5.5, torch 2.15.0, torchaudio 2.11.1, onnxruntime 1.32.0, scipy 1.18.1, yt-dlp 2026.12.12, av (new), tokenizers (new).
- Added this audit: `opencv-python-headless 5.1.0`, `scenedetect 0.7.4`, `faster-whisper 1.2.1` (+ ctranslate2 4.9.5, av 19.1.0).

## 5) Conflicts / Risks Noted

- **Disk space low (~26 GB free).** Video processing needs headroom; recommend freeing space or using an external drive for `storage/`.
- **No CUDA/GPU.** All ML inference is CPU-bound. Use small/int8 Whisper models; expect slow transcription on long videos.
- **n8n already running (separate project).** Do not create a second n8n instance on port 5678. Reuse existing n8n or add an isolated compose project on a different port only if needed.
- **Ollama memory capped at 4 GB in its compose.** Sufficient for 3B/4B models; larger models will not fit.
- **Secrets/env files exist in other projects** — none were read or exposed; new project `.gitignore` excludes env/secret files.

## 6) CapCut Desktop (added in architecture update)
- **Installed:** Yes — `C:\Users\pc\AppData\Local\CapCut\`
- **Active version:** 10.1.0.4336 (per ProductInfo.xml / Configure.ini)
- **Projects:** `C:\Users\pc\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft\` (JSON draft format, observed read-only)
- **Public desktop API:** none assumed. CLI automation not evidenced.
- **Integration decision:** CapCut is the primary professional finishing editor; FFmpeg/Python handle pre-processing. Safe default = CapCut Handoff Package (assets + SRT + edit instructions) + manual finish/export back for approval. See `CAPCUT_INTEGRATION.md`.
