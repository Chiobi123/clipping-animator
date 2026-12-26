from __future__ import annotations
import json
from pathlib import Path
from typing import Callable

def _fmt_ts(s: float) -> str:
    s = max(0, s)
    h = int(s // 3600); m = int((s % 3600) // 60); sec = int(s % 60); ms = int((s - int(s)) * 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"

def write_srt(segments: list[dict], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{_fmt_ts(seg['start'])} --> {_fmt_ts(seg['end'])}")
        lines.append(seg.get('text','').strip())
        lines.append('')
    path.write_text("\n".join(lines), encoding='utf-8')
    return path

def mock_transcribe(duration_s: float, reason: str = "") -> dict:
    # Deterministic mock segments so the pipeline is testable without model download.
    templates = [
        "Welcome to this demo video.",
        "Here is the first key idea with a clear hook.",
        "This part explains an important tip in simple terms.",
        "Now we show a practical example worth clipping.",
        "Another strong moment with a useful takeaway.",
        "Thanks for watching and follow for more.",
    ]
    seg_len = max(3.0, min(6.0, duration_s / max(1, len(templates))))
    segments = []
    t = 0.0
    i = 0
    while t < duration_s - 0.5 and i < 24:
        end = min(duration_s, t + seg_len)
        text = templates[i % len(templates)]
        words = []
        toks = [w for w in text.replace("\n", " ").split(" ") if w]
        if toks:
            step = (end - t) / max(1, len(toks))
            for j, tok in enumerate(toks):
                ws = t + j * step
                we = min(end, ws + step)
                words.append({"start": round(ws, 3), "end": round(we, 3), "word": tok, "prob": 0.5})
        segments.append({"start": round(t, 3), "end": round(end, 3), "text": text, "words": words})
        t = end
        i += 1
    if not segments:
        segments = [{"start": 0.0, "end": min(duration_s, 5.0), "text": "Demo clip content.", "words": []}]
    return {"model": "MOCK", "is_mock": True, "language": "en", "segments": segments, "text": " ".join(s["text"] for s in segments), "fallback_reason": reason}

def transcribe(audio_path: Path, duration_s: float, model_name: str, device: str, compute_type: str, allow_download: bool = False, log: Callable[[str],None]=print) -> dict:
    # Try faster-whisper. If model isn't available locally and download not allowed, fall back to mock.
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        reason = f"faster-whisper unavailable: {e}"
        log(f"{reason}; using MOCK transcript")
        return mock_transcribe(duration_s, reason=reason)

    try:
        # local_files_only when not allowing download
        kwargs = {"device": device, "compute_type": compute_type}
        if not allow_download:
            kwargs["local_files_only"] = True
        try:
            model = WhisperModel(model_name, **kwargs)
        except TypeError:
            # older/newer API differences
            if not allow_download:
                reason = "local_files_only not supported by this faster-whisper version"
                log(f"{reason}; using MOCK to avoid download")
                return mock_transcribe(duration_s, reason=reason)
            model = WhisperModel(model_name, device=device, compute_type=compute_type)
        segs, info = model.transcribe(str(audio_path), beam_size=1, word_timestamps=True, vad_filter=False)
        segments = []
        for s in segs:
            words = []
            if getattr(s, "words", None):
                for w in s.words:
                    if w.start is None or w.end is None:
                        continue
                    words.append({"start": round(float(w.start), 3), "end": round(float(w.end), 3), "word": (w.word or "").strip(), "prob": round(float(getattr(w, "probability", 0.0) or 0.0), 3)})
            segments.append({"start": round(float(s.start), 3), "end": round(float(s.end), 3), "text": (s.text or "").strip(), "words": words})
        if not segments:
            reason = "Whisper returned no segments"
            log(f"{reason}; using MOCK")
            return mock_transcribe(duration_s, reason=reason)
        return {"model": model_name, "is_mock": False, "language": getattr(info, 'language', None), "segments": segments, "text": " ".join(s["text"] for s in segments)}
    except Exception as e:
        reason = f"Whisper transcription unavailable: {e}"
        log(f"{reason}; using MOCK transcript (no model download)")
        return mock_transcribe(duration_s, reason=reason)
