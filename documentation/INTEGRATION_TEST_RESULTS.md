# Integration Test Results

**Date:** 2026-12-26  
**Mode:** safe/local-only. No private videos used. No external uploads. No secrets exposed.

| # | Test | Method | Result |
|---|---|---|---|
| 1 | Python execution | `python -c "print('python ok')"` | PASS (3.12.10) |
| 2 | FFmpeg video processing | generated synthetic 1s 320x240 MP4 via ffmpeg | PASS |
| 3 | FFprobe video inspection | `ffprobe -print_format json -show_format -show_streams` on synthetic MP4 | PASS (1 stream, duration 1.0s) |
| 4 | Docker operation | `docker ps` / `docker compose ls` / existing containers healthy | PASS (engine 29.9.2, compose v5.6.1) |
| 5 | n8n accessibility | `GET http://127.0.0.1:5678/healthz` | PASS (HTTP 200, n8n 2.46.6) |
| 6 | Python -> FFmpeg | Python `subprocess.run(['ffmpeg', ...])` clip/copy cut to project storage | PASS (returncode 0, output created) |
| 7 | Python -> Ollama | Python `urllib` GET `http://127.0.0.1:11434/api/tags` | PASS (models: qwen3:4b-nothink, qwen3:4b, llama3.2:3b) |
| 8 | Docker service communication | Existing compose services running on shared network; n8n/ollama ports reachable from host | PASS (observed running/healthy) |
| 9 | Storage permissions | create/read/delete temp file in `storage/originals/` | PASS |
| 10 | Video-processing deps | `import cv2`, `scenedetect` detect on synthetic video, `from faster_whisper import WhisperModel` | PASS |

## Not tested (and why)
- **faster-whisper model download/inference**: would download model files (100s MB+) and consume disk/time; import verified only. Run a real transcription test after you confirm disk budget.
- **yt-dlp real download**: no external media downloaded during audit (per rules). Version verified.
- **GPU/CUDA**: no NVIDIA/CUDA hardware present.
- **Publishing adapters**: no social accounts connected (by design).
- **PostgreSQL/Redis runtime**: not deployed (not needed yet).

## Overall
Core local toolchain for the MVP (Python + FFmpeg/FFprobe + Docker + n8n + Ollama + yt-dlp + OpenCV + PySceneDetect + faster-whisper import) is **operational**.
