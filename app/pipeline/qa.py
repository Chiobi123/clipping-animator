from __future__ import annotations
import json
from pathlib import Path
from .ffmpeg import ffprobe_info, run


def _add_check(report: dict, name: str, ok: bool, detail: str, severity: str = "blocking"):
    """severity: blocking|warning|info"""
    report["checks"].append({"name": name, "pass": ok, "detail": detail, "severity": severity})
    if not ok:
        if severity == "blocking":
            report["errors"].append(f"{name}: {detail}")
        elif severity == "warning":
            report["warnings"].append(f"{name}: {detail}")


def analyze_export(path: Path, expected: dict | None = None) -> dict:
    """Quality checks for an exported render (measured via ffprobe/ffmpeg)."""
    expected = expected or {}
    report = {"ok": False, "path": str(path), "checks": [], "measured": {}, "warnings": [], "errors": []}
    if not path.exists() or not path.is_file():
        report["errors"].append("File missing")
        report["summary"] = "FAIL"
        return report

    # ffprobe
    try:
        info = ffprobe_info(path)
        report["measured"].update({k: info.get(k) for k in ["duration_s","width","height","fps","vcodec","acodec","size_bytes"]})
        _add_check(report, "ffprobe", True, "Decoded metadata", "blocking")
    except Exception as e:
        _add_check(report, "ffprobe", False, str(e), "blocking")
        report["summary"] = "FAIL"
        return report

    # basic presence
    has_video = bool(info.get("vcodec")) and bool(info.get("width"))
    has_audio = bool(info.get("acodec"))
    _add_check(report, "video_stream", has_video, f"vcodec={info.get('vcodec')} {info.get('width')}x{info.get('height')}", "blocking")
    _add_check(report, "audio_stream", has_audio, f"acodec={info.get('acodec')}", "warning")

    # duration
    dur = float(info.get("duration_s") or 0)
    exp_dur = expected.get("duration_s")
    if exp_dur:
        delta = abs(dur - float(exp_dur))
        pass_dur = delta <= max(2.0, float(exp_dur) * 0.15)
        _add_check(report, "duration", pass_dur, f"actual={dur:.2f}s expected~={float(exp_dur):.2f}s delta={delta:.2f}s", "blocking")
    else:
        _add_check(report, "duration", dur > 0, f"duration={dur:.2f}s", "blocking")

    # aspect
    w, h = int(info.get("width") or 0), int(info.get("height") or 0)
    aspect = (w / h) if h else None
    exp_aspect = expected.get("aspect")  # "9:16"|"1:1"|"16:9"
    if exp_aspect and aspect:
        targets = {"9:16": 9/16, "1:1": 1.0, "16:9": 16/9}
        target = targets.get(exp_aspect)
        pass_aspect = abs(aspect - target) < 0.05 if target else True
        _add_check(report, "aspect_ratio", pass_aspect, f"actual={aspect:.3f} expected={exp_aspect}", "blocking")
    else:
        _add_check(report, "aspect_ratio", bool(aspect), f"ratio={aspect:.3f}" if aspect else "unknown", "warning")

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
        _add_check(report, "black_frames", ok, f"segments={len(black_durs)} max={report['measured']['max_black_s']}s", "warning")
    except Exception as e:
        _add_check(report, "black_frames", True, f"skipped: {e}", "info")

    # silencedetect
    try:
        r = run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-35dB:d=1.0", "-f", "null", "-"], timeout=120)
        txt = (r.stderr or "") + (r.stdout or "")
        import re
        sil = [float(m.group(1)) for m in re.finditer(r"silence_duration:\s*([0-9.]+)", txt)]
        report["measured"]["silence_segments"] = len(sil)
        report["measured"]["max_silence_s"] = round(max(sil), 2) if sil else 0.0
        ok = (max(sil) < 3.0) if sil else True
        _add_check(report, "silence", ok, f"segments={len(sil)} max={report['measured']['max_silence_s']}s", "warning")
    except Exception as e:
        _add_check(report, "silence", True, f"skipped: {e}", "info")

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
        _add_check(report, "loudness", ok, f"mean={mean_v}dB max={max_v}dB", "warning")
    except Exception as e:
        _add_check(report, "loudness", True, f"skipped: {e}", "info")

    # decode test (small)
    try:
        r = run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], timeout=120)
        ok = r.returncode == 0
        detail = "decode ok" if ok else (r.stderr or "")[-200:]
        _add_check(report, "decode", ok, detail, "blocking")
    except Exception as e:
        _add_check(report, "decode", False, str(e), "blocking")

    # safe-area heuristic for captions (based on aspect only)
    if aspect:
        portrait = aspect < 0.8
        _add_check(report, "caption_safe_area", True, "Heuristic only: for 9:16 keep captions within central safe area; verify in CapCut." if portrait else "Heuristic only: verify caption placement in CapCut.", "info")

    blocking_fails = [c for c in report["checks"] if c.get("severity") == "blocking" and not c["pass"]]
    warning_fails = [c for c in report["checks"] if c.get("severity") == "warning" and not c["pass"]]
    report["ok"] = len(blocking_fails) == 0 and len(report["errors"]) == 0
    if not report["ok"]:
        report["summary"] = "FAIL"
    elif warning_fails or report["warnings"]:
        report["summary"] = "PASS WITH WARNINGS"
    else:
        report["summary"] = "PASS"
    report["blocking_failures"] = [c["name"] for c in blocking_fails]
    report["warning_failures"] = [c["name"] for c in warning_fails]
    return report
