# Installed Components (verified)

Verified by actual command/import execution on 2026-12-26. Versions shown are observed versions.

## System
- Windows 11 Pro 10.0.22621 (64-bit), PowerShell 5.1.22621.4249
- CPU: Intel i5-7300U (2C/4T), RAM: 16 GB, GPU: Intel HD 620 (integrated, no CUDA)

## Runtimes / Tools
- Python 3.12.10 (`C:\Users\pc\AppData\Local\Programs\Python\Python312\python.exe`), pip 25.0.1
- Node.js v24.18.0, npm 11.16.0
- Git 2.55.0.windows.5
- Docker 29.9.2, Docker Compose v5.6.1 (engine running)
- FFmpeg 9.1-full_build-www.gyan.dev (works)
- FFprobe 9.1-full_build-www.gyan.dev (works)
- yt-dlp 2026.12.12 (CLI + Python package)

## Running Docker Services (pre-existing, untouched)
- n8n 2.46.6 — `127.0.0.1:5678` (healthy)
- ollama 0.40.15 — `127.0.0.1:11434` (models: qwen3:4b-nothink, qwen3:4b, llama3.2:3b)
- node-red (latest) — `127.0.0.1:1880`
- mosquitto (latest) — `127.0.0.1:1883`
- chatui (nginx:alpine) — `127.0.0.1:8090`

## Python Packages (relevant)
- numpy 2.5.5, scipy 1.18.1
- torch 2.15.0, torchaudio 2.11.1, onnxruntime 1.32.0
- opencv-python-headless 5.1.0 (cv2 import OK)
- scenedetect 0.7.4 (import + synthetic detection OK)
- faster-whisper 1.2.1 (import OK)
- ctranslate2 4.9.5, av 19.1.0, tokenizers 0.23.3
- yt-dlp 2026.12.12

## Not Installed (and status)
- GitHub CLI (`gh`) — missing; optional
- OpenAI Whisper (whisper) — missing; not needed (faster-whisper preferred)
- MoviePy — missing; deferred
- ImageMagick — missing; not needed now
- Redis — missing; deferred
- PostgreSQL running container — missing; image exists, deferred
- Zapier — not present/not needed

## Creative Editor (primary finishing)
- CapCut Desktop 10.1.0.4336 — installed at `C:\Users\pc\AppData\Local\CapCut\` (detected, not modified). Draft projects stored under `User Data\Projects\com.lveditor.draft\`.
