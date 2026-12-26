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

def _reliability(segments: list[dict], duration_s: float, model_name: str, is_mock: bool, language: str | None) -> dict:
    """Heuristic reliability signals. Does not claim semantic correctness."""
    duration_s = max(0.1, float(duration_s or 0.1))
    text = " ".join((s.get("text") or "") for s in segments).strip()
    words = [w for w in text.split() if w]
    word_count = len(words)
    seg_dur = sum(max(0.0, float(s.get("end", 0)) - float(s.get("start", 0))) for s in segments)
    coverage = min(1.0, seg_dur / duration_s)
    wpm = word_count / (duration_s / 60.0)
    # gaps
    gaps = []
    prev = 0.0
    for s in sorted(segments, key=lambda x: float(x.get("start", 0))):
        st = float(s.get("start", 0)); en = float(s.get("end", st))
        g = max(0.0, st - prev)
        if g >= 15.0: gaps.append(round(g, 2))
        prev = max(prev, en)
    tail_gap = max(0.0, duration_s - prev)
    if tail_gap >= 15.0: gaps.append(round(tail_gap, 2))
    max_gap = max(gaps) if gaps else 0.0
    # avg word prob if present
    probs = []
    for s in segments:
        for w in (s.get("words") or []):
            p = w.get("prob")
            if p is not None:
                try: probs.append(float(p))
                except Exception: pass
    avg_word_prob = round(sum(probs)/len(probs), 3) if probs else None
    warnings = []
    unreliable = False
    if is_mock:
        unreliable = True
        warnings.append("Mock transcript used (no real speech model output).")
    if not is_mock:
        if word_count < 20 and duration_s > 60:
            unreliable = True; warnings.append("Very little transcribed speech for video length.")
        if coverage < 0.15 and duration_s > 60:
            unreliable = True; warnings.append("Low transcript coverage (large untranscribed gaps).")
        if wpm < 20 and duration_s > 90:
            unreliable = True; warnings.append("Very low words-per-minute; transcript may be wrong language or poor quality.")
        if max_gap > 120 and duration_s > 180:
            warnings.append("Large timestamp gaps detected; transcript may be incomplete.")
            if coverage < 0.25: unreliable = True
        if avg_word_prob is not None and avg_word_prob < 0.35:
            unreliable = True; warnings.append("Low average word confidence.")
        # English-only model heuristic: base.en/small.en etc on likely non-English audio can hallucinate English.
        if str(model_name).lower().endswith('.en') and (wpm < 35 and duration_s > 120 and coverage < 0.35):
            unreliable = True
            warnings.append("English-only model produced sparse/low-confidence output; source audio may not be English. Do not treat as successful transcription.")
    status = "mock" if is_mock else ("unreliable" if unreliable else ("warning" if warnings else "ok"))
    return {
        "status": status,
        "is_reliable": (not is_mock) and (not unreliable),
        "warnings": warnings,
        "metrics": {
            "duration_s": round(duration_s, 3),
            "segment_count": len(segments),
            "word_count": word_count,
            "coverage_ratio": round(coverage, 4),
            "words_per_minute": round(wpm, 2),
            "max_gap_s": round(max_gap, 2),
            "gap_count_15s_plus": len(gaps),
            "avg_word_prob": avg_word_prob,
            "model": model_name,
            "language": language,
        },
    }


def transcribe(audio_path: Path, duration_s: float, model_name: str, device: str, compute_type: str, allow_download: bool = False, log: Callable[[str],None]=print) -> dict:
    # Try faster-whisper. If model isn't available locally and download not allowed, fall back to mock.
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        reason = f"faster-whisper unavailable: {e}"
        log(f"{reason}; using MOCK transcript")
        m = mock_transcribe(duration_s, reason=reason)
        m["reliability"] = _reliability(m["segments"], duration_s, m.get("model","MOCK"), True, m.get("language"))
        return m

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
                m = mock_transcribe(duration_s, reason=reason)
                m["reliability"] = _reliability(m["segments"], duration_s, m.get("model","MOCK"), True, m.get("language"))
                return m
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
            segments.append({
                "start": round(float(s.start), 3), "end": round(float(s.end), 3), "text": (s.text or "").strip(),
                "words": words,
                "avg_logprob": round(float(getattr(s, "avg_logprob", 0.0) or 0.0), 4),
                "no_speech_prob": round(float(getattr(s, "no_speech_prob", 0.0) or 0.0), 4),
            })
        if not segments:
            reason = "Whisper returned no segments"
            log(f"{reason}; using MOCK")
            m = mock_transcribe(duration_s, reason=reason)
            m["reliability"] = _reliability(m["segments"], duration_s, m.get("model","MOCK"), True, m.get("language"))
            return m
        out = {"model": model_name, "is_mock": False, "language": getattr(info, 'language', None), "segments": segments, "text": " ".join(s["text"] for s in segments)}
        out["reliability"] = _reliability(segments, duration_s, model_name, False, out.get("language"))
        for wmsg in out["reliability"].get("warnings", []):
            log(f"Transcript reliability warning: {wmsg}")
        return out
    except Exception as e:
        reason = f"Whisper transcription unavailable: {e}"
        log(f"{reason}; using MOCK transcript (no model download)")
        m = mock_transcribe(duration_s, reason=reason)
        m["reliability"] = _reliability(m["segments"], duration_s, m.get("model","MOCK"), True, m.get("language"))
        return m
