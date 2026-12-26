from __future__ import annotations
import json
from pathlib import Path
from .ffmpeg import ffprobe_info, run


def analyze_export(path: Path, expected: dict | None = None) -> dict:
    """Quality checks for an exported render (measured via ffprobe/ffmpeg)."""
    expected = expected or {}
    report = {"ok": False, "path": str(path), "checks": [], "measured": {}, "warnings": [], "errors": []}
    if not path.exists() or not path.is_file():
        report["errors"].append("File missing")
        return report

    # ffprobe
    try:
        info = ffprobe_info(path)
        report["measured"].update({k: info.get(k) for k in ["duration_s","width","height","fps","vcodec","acodec","size_bytes"]})
        report["checks"].append({"name": "ffprobe", "pass": True, "detail": "Decoded metadata"})
    except Exception as e:
        report["errors"].append(f"ffprobe failed: {e}")
        report["checks"].append({"name": "ffprobe", "pass": False, "detail": str(e)})
        return report

    # basic presence
    has_video = bool(info.get("vcodec")) and bool(info.get("width"))
    has_audio = bool(info.get("acodec"))
    report["checks"].append({"name": "video_stream", "pass": has_video, "detail": f"vcodec={info.get('vcodec')} {info.get('width')}x{info.get('height')}"})
    report["checks"].append({"name": "audio_stream", "pass": has_audio, "detail": f"acodec={info.get('acodec')}"})
    if not has_video: report["errors"].append("Missing video stream")
    if not has_audio: report["warnings"].append("Missing audio stream")

    # duration
    dur = float(info.get("duration_s") or 0)
    exp_dur = expected.get("duration_s")
    if exp_dur:
        delta = abs(dur - float(exp_dur))
        pass_dur = delta <= max(2.0, float(exp_dur) * 0.15)
        report["checks"].append({"name": "duration", "pass": pass_dur, "detail": f"actual={dur:.2f}s expected~={float(exp_dur):.2f}s delta={delta:.2f}s"})
        if not pass_dur: report["warnings"].append("Duration differs from expected clip window")
    else:
        report["checks"].append({"name": "duration", "pass": dur > 0, "detail": f"duration={dur:.2f}s"})

    # aspect
    w, h = int(info.get("width") or 0), int(info.get("height") or 0)
    aspect = (w / h) if h else None
    exp_aspect = expected.get("aspect")  # "9:16"|"1:1"|"16:9"
    if exp_aspect and aspect:
        targets = {"9:16": 9/16, "1:1": 1.0, "16:9": 16/9}
        target = targets.get(exp_aspect)
        pass_aspect = abs(aspect - target) < 0.05 if target else True
        report["checks"].append({"name": "aspect_ratio", "pass": pass_aspect, "detail": f"actual={aspect:.3f} expected={exp_aspect}"})
        if not pass_aspect: report["warnings"].append(f"Aspect ratio differs from expected {exp_aspect}")
    else:
        report["checks"].append({"name": "aspect_ratio", "pass": bool(aspect), "detail": f"ratio={aspect:.3f}" if aspect else "unknown"})

    # blackdetect (sampled/limited) - best effort
    try:
        r = run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf", "blackdetect=d=0.5:pix_th=0.10", "-an", "-f", "null", "-"], timeout=120)
        txt = (r.stderr or "") + (r.stdout or "")
        black_durs = []
        import re
        for m in re.finditer(r"black_duration:([0-9.]+)", txt):
            black_durs.append(float(m.group(1)))
        report["measured"]["black_segments"] = len(black_durs)
        report["measured"]["max_black_s"] = round(max(black_durs), 2) if black_durs else 0.0
        ok = (max(black_durs) < 2.0) if black_durs else True
        report["checks"].append({"name": "black_frames", "pass": ok, "detail": f"segments={len(black_durs)} max={report['measured']['max_black_s']}s"})
        if not ok: report["warnings"].append("Long black frame section detected")
    except Exception as e:
        report["checks"].append({"name": "black_frames", "pass": True, "detail": f"skipped: {e}"})

    # silencedetect
    try:
        r = run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-35dB:d=1.0", "-f", "null", "-"], timeout=120)
        txt = (r.stderr or "") + (r.stdout or "")
        import re
        sil = [float(m.group(1)) for m in re.finditer(r"silence_duration:\s*([0-9.]+)", txt)]
        report["measured"]["silence_segments"] = len(sil)
        report["measured"]["max_silence_s"] = round(max(sil), 2) if sil else 0.0
        ok = (max(sil) < 3.0) if sil else True
        report["checks"].append({"name": "silence", "pass": ok, "detail": f"segments={len(sil)} max={report['measured']['max_silence_s']}s"})
        if not ok: report["warnings"].append("Long silence detected")
    except Exception as e:
        report["checks"].append({"name": "silence", "pass": True, "detail": f"skipped: {e}"})

    # loudness (mean/max)
    try:
        r = run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], timeout=120)
        txt = (r.stderr or "") + (r.stdout or "")
        import re
        def grab(key):
            m = re.search(rf"{re.escape(key)}:\s*([-0-9.]+)", txt)
            return float(m.group(1)) if m else None
        mean_v = grab("mean_volume"); max_v = grab("max_volume")
        report["measured"]["mean_volume_db"] = mean_v
        report["measured"]["max_volume_db"] = max_v
        ok = True
        if mean_v is not None and mean_v < -35: ok = False
        report["checks"].append({"name": "loudness", "pass": ok, "detail": f"mean={mean_v}dB max={max_v}dB"})
        if not ok: report["warnings"].append("Audio is very quiet")
    except Exception as e:
        report["checks"].append({"name": "loudness", "pass": True, "detail": f"skipped: {e}"})

    # decode test (small)
    try:
        r = run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], timeout=120)
        ok = r.returncode == 0
        detail = "decode ok" if ok else (r.stderr or "")[-200:]
        report["checks"].append({"name": "decode", "pass": ok, "detail": detail})
        if not ok: report["errors"].append("File failed ffmpeg decode check")
    except Exception as e:
        report["checks"].append({"name": "decode", "pass": False, "detail": str(e)})
        report["errors"].append("Decode check failed")

    # safe-area heuristic for captions (based on aspect only)
    if aspect:
        portrait = aspect < 0.8
        report["checks"].append({"name": "caption_safe_area", "pass": True, "detail": "Heuristic only: for 9:16 keep captions within central safe area; verify in CapCut." if portrait else "Heuristic only: verify caption placement in CapCut."})

    hard_fail = any(not c["pass"] for c in report["checks"] if c["name"] in ("ffprobe","video_stream","decode"))
    report["ok"] = (not hard_fail) and len(report["errors"]) == 0
    report["summary"] = "PASS" if report["ok"] and not report["warnings"] else ("PASS WITH WARNINGS" if report["ok"] else "FAIL")
    return report
