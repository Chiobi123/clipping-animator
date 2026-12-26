from __future__ import annotations
import json, os, shutil, threading, time, traceback, platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import settings
from ..db import q1, q, ex, now, init_db
from ..services.storage import storage_root, sub, has_space_for_real_job, disk_info, safe_name
from ..pipeline.ffmpeg import ffprobe_info
from ..services.pipeline import run_pipeline


def _ts_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _safe_mkdir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=False)
    return p


def _bytes_to_mb(n: int | float | None) -> float | None:
    if n is None: return None
    return round(float(n) / (1024 * 1024), 2)


def _dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except Exception:
                pass
    return total


def _proc_memory_mb() -> dict:
    """Best-effort process memory. psutil optional; Windows ctypes fallback."""
    out = {"method": None, "rss_mb": None, "vms_mb": None}
    try:
        import psutil  # type: ignore
        proc = psutil.Process(os.getpid())
        mi = proc.memory_info()
        out.update({"method": "psutil", "rss_mb": _bytes_to_mb(mi.rss), "vms_mb": _bytes_to_mb(getattr(mi, 'vms', None))})
        return out
    except Exception:
        pass
    # Windows fallback via ctypes (no extra dependency)
    try:
        import ctypes
        from ctypes import wintypes, sizeof, byref
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ('cb', wintypes.DWORD),
                ('PageFaultCount', wintypes.DWORD),
                ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t),
                ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t),
            ]
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = sizeof(counters)
        handle = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(handle, byref(counters), counters.cb):
            out.update({"method": "ctypes.psapi", "rss_mb": _bytes_to_mb(counters.WorkingSetSize), "vms_mb": _bytes_to_mb(counters.PagefileUsage), "peak_rss_mb": _bytes_to_mb(counters.PeakWorkingSetSize)})
            return out
    except Exception:
        pass
    return out


class ResourceSampler:
    """Samples process RSS/CPU periodically. psutil optional; falls back to RSS-only."""

    def __init__(self, interval_s: float = 1.0):
        self.interval_s = interval_s
        self.samples: list[dict] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._psutil = None
        self._proc = None
        self.peak_rss_mb: float | None = None
        self.peak_vms_mb: float | None = None
        self.cpu_available = False

    def start(self):
        try:
            import psutil  # type: ignore
            self._psutil = psutil
            self._proc = psutil.Process(os.getpid())
            self._proc.cpu_percent(None)  # prime
            self.cpu_available = True
        except Exception:
            self._psutil = None
            self._proc = None
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="resource-sampler")
        self._thread.start()

    def _sample(self) -> dict:
        s = {"t": round(time.perf_counter(), 3), "rss_mb": None, "vms_mb": None, "cpu_percent": None}
        try:
            if self._proc is not None:
                mi = self._proc.memory_info()
                s["rss_mb"] = _bytes_to_mb(mi.rss)
                s["vms_mb"] = _bytes_to_mb(getattr(mi, 'vms', None))
                try:
                    s["cpu_percent"] = float(self._proc.cpu_percent(None))
                except Exception:
                    s["cpu_percent"] = None
            else:
                m = _proc_memory_mb()
                s["rss_mb"] = m.get("rss_mb")
                s["vms_mb"] = m.get("vms_mb")
                if m.get("peak_rss_mb") is not None:
                    self.peak_rss_mb = max(self.peak_rss_mb or 0.0, float(m["peak_rss_mb"]))
        except Exception:
            pass
        if s["rss_mb"] is not None:
            self.peak_rss_mb = max(self.peak_rss_mb or 0.0, s["rss_mb"])
        if s["vms_mb"] is not None:
            self.peak_vms_mb = max(self.peak_vms_mb or 0.0, s["vms_mb"])
        return s

    def _run(self):
        while not self._stop.is_set():
            self.samples.append(self._sample())
            self._stop.wait(self.interval_s)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        # final sample
        self.samples.append(self._sample())

    def summary(self) -> dict:
        cpu_vals = [s["cpu_percent"] for s in self.samples if isinstance(s.get("cpu_percent"), (int, float))]
        return {
            "available": {
                "rss": any(s.get("rss_mb") is not None for s in self.samples),
                "cpu_percent": bool(cpu_vals),
                "method": "psutil" if self._psutil else "ctypes.psapi/fallback",
            },
            "peak_rss_mb": self.peak_rss_mb,
            "peak_vms_mb": self.peak_vms_mb,
            "cpu_percent_avg": round(sum(cpu_vals) / len(cpu_vals), 2) if cpu_vals else None,
            "cpu_percent_max": round(max(cpu_vals), 2) if cpu_vals else None,
            "samples_count": len(self.samples),
            "interval_s": self.interval_s,
        }


def _estimate_output_mb(source_size_bytes: int | None, duration_s: float | None) -> dict:
    # Rough heuristic (labeled): source clips/renders can be ~1-3x source for short clips plus previews.
    src_mb = _bytes_to_mb(source_size_bytes) or 0.0
    est = round(max(200.0, src_mb * 2.5), 2)
    return {
        "method": "heuristic",
        "note": "Rough estimate only (not measured): ~2.5x source size, min 200MB. Real output depends on clip count/duration/renders.",
        "source_mb": src_mb,
        "estimated_required_mb": est,
        "estimated_required_gb": round(est / 1024, 2),
    }


def _collect_video_info(path: Path) -> dict:
    info = {"path": str(path), "filename": path.name, "size_bytes": path.stat().st_size if path.exists() else None}
    info["size_mb"] = _bytes_to_mb(info["size_bytes"])
    try:
        probe = ffprobe_info(path)
        info.update({
            "duration_s": probe.get("duration_s"),
            "width": probe.get("width"),
            "height": probe.get("height"),
            "fps": probe.get("fps"),
            "vcodec": probe.get("vcodec"),
            "acodec": probe.get("acodec"),
            "aspect_ratio": round(probe["width"] / probe["height"], 4) if probe.get("width") and probe.get("height") else None,
            "probe": probe,
        })
    except Exception as e:
        info["probe_error"] = str(e)
    return info


def _collect_clip_eval(video_id: int, job_id: int) -> dict:
    clips = q("SELECT * FROM clips WHERE job_id=? ORDER BY idx ASC", (job_id,))
    out = []
    for c in clips:
        meta = {}
        try:
            meta = json.loads(c.get("meta_json") or "{}")
        except Exception:
            meta = {"meta_json_parse_error": True}
        handoff = Path(c.get("handoff_dir") or "")
        files = sorted([p.name for p in handoff.iterdir()]) if handoff.exists() else []
        # subtitle cue checks
        srt_path = Path(c.get("srt_path") or "")
        srt_text = srt_path.read_text(encoding="utf-8", errors="ignore") if srt_path.exists() else ""
        cue_count = srt_text.count("\n\n") if srt_text.strip() else 0
        ass_path = handoff / "subtitles.ass"
        out.append({
            "clip_id": c.get("id"),
            "idx": c.get("idx"),
            "start_s": c.get("start_s"), "end_s": c.get("end_s"), "duration_s": c.get("duration_s"),
            "score": c.get("score"), "confidence": c.get("confidence"),
            "hook_type": c.get("hook_type"),
            "dimension_scores": json.loads(c.get("score_breakdown_json") or "{}"),
            "weaknesses": json.loads(c.get("weaknesses_json") or "[]"),
            "explanation": c.get("explanation"),
            "transcript_excerpt": c.get("transcript_excerpt"),
            "handoff_files": files,
            "srt_available": srt_path.exists(),
            "ass_available": ass_path.exists(),
            "srt_cue_count_approx": cue_count,
            "meta_source": meta.get("source"),
            "semantic_used": meta.get("semantic_used"),
            "is_mock_transcript": meta.get("is_mock_transcript"),
            "analysis_coverage": meta.get("analysis_coverage"),
        })
    return {"count": len(out), "clips": out}


def _collect_output_manifest(video_id: int, job_id: int, video_info: dict) -> dict:
    gen = sub("generated_clips") / f"video_{video_id}"
    trans = sub("transcripts") / f"video_{video_id}"
    files = []
    for root in [gen, trans]:
        if root.exists():
            for p in root.rglob("*"):
                if p.is_file():
                    files.append({"path": str(p), "size_bytes": p.stat().st_size, "rel": str(p.relative_to(storage_root()))})
    return {
        "generated_clips_dir": str(gen),
        "transcripts_dir": str(trans),
        "file_count": len(files),
        "total_bytes": sum(f["size_bytes"] for f in files),
        "total_mb": _bytes_to_mb(sum(f["size_bytes"] for f in files)),
        "files": files,
    }


def _collect_warnings(job_id: int) -> list[dict]:
    logs = q("SELECT * FROM logs WHERE job_id=? ORDER BY id ASC", (job_id,))
    return [l for l in logs if (l.get("level") or "").lower() in ("warn", "warning", "error")]


def run_validation(*, source_path: str | None = None, synthetic: bool = False, synthetic_duration: int = 24,
                   preference: str = "general", run_label: str = "") -> dict:
    """Run validation through the existing pipeline. For real media, enforces storage guard."""
    init_db()
    run_id = f"{_ts_id()}_{'synthetic' if synthetic else 'real'}"
    run_dir = _safe_mkdir(storage_root() / "validation_runs" / run_id)
    (run_dir / "notes.txt").write_text(f"run_id={run_id}\nlabel={run_label}\nsynthetic={synthetic}\n", encoding="utf-8")

    report: dict[str, Any] = {
        "run_id": run_id,
        "run_label": run_label,
        "synthetic": synthetic,
        "real_media": not synthetic,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "platform": {"system": platform.system(), "release": platform.release(), "python": platform.python_version(), "machine": platform.machine()},
        "settings": {
            "storage_root": str(settings.storage_root),
            "db_path": str(settings.db_path),
            "whisper_model": settings.whisper_model,
            "whisper_device": settings.whisper_device,
            "whisper_compute_type": settings.whisper_compute_type,
            "min_free_gb_real": settings.min_free_gb_real,
        },
        "warnings": [],
        "errors": [],
    }

    sampler = ResourceSampler(interval_s=1.0)
    metrics: dict[str, Any] = {"stage_timings_s": {}}
    job_id = None
    video_id = None
    try:
        # Preflight / storage guard
        disk_before = disk_info()
        report["disk_before"] = disk_before
        ok, msg = has_space_for_real_job()
        report["storage_check"] = {"ok": ok, "message": msg}
        if (not synthetic) and (not ok):
            raise RuntimeError(f"Storage guard blocked real-media run: {msg}")
        if (not synthetic) and disk_before["free_gb"] < settings.min_free_gb_real:
            raise RuntimeError("Insufficient free space for real-media validation")

        # Resolve source
        if synthetic:
            from ..pipeline.ffmpeg import make_synthetic_video
            src = sub("originals") / f"validation_synth_{run_id}.mp4"
            make_synthetic_video(src, duration=synthetic_duration)
            source_type = "synthetic"
            report["source_note"] = "Synthetic fixture generated locally (no real footage)."
        else:
            if not source_path:
                raise ValueError("source_path required for real-media validation")
            src = Path(source_path)
            if not src.exists() or not src.is_file():
                raise FileNotFoundError(f"Source file not found: {src}")
            # Do NOT copy/transcode before storage check (already checked). Copy into storage now.
            name = safe_name(src.name)
            dest = sub("originals") / f"val_{run_id}_{name}"
            # estimate output needs before copy? copy is needed for pipeline; check free space vs source+estimate
            est = _estimate_output_mb(src.stat().st_size, None)
            report["output_estimate"] = est
            free_bytes = shutil.disk_usage(str(storage_root())).free
            needed_bytes = src.stat().st_size + int(est["estimated_required_mb"] * 1024 * 1024)
            if free_bytes < needed_bytes:
                raise RuntimeError(f"Insufficient space for source copy + estimated output. free={_bytes_to_mb(free_bytes)}MB needed~={_bytes_to_mb(needed_bytes)}MB")
            shutil.copy2(src, dest)
            src = dest
            source_type = "local"

        video_info = _collect_video_info(src)
        report["video"] = video_info
        if not synthetic:
            # refine estimate with duration
            report["output_estimate"] = _estimate_output_mb(video_info.get("size_bytes"), video_info.get("duration_s"))
            # re-check with duration-aware estimate
            free_bytes = shutil.disk_usage(str(storage_root())).free
            needed = int(report["output_estimate"]["estimated_required_mb"] * 1024 * 1024)
            if free_bytes < needed:
                raise RuntimeError(f"Free space may be insufficient after copy (heuristic). free={_bytes_to_mb(free_bytes)}MB est_needed={_bytes_to_mb(needed)}MB")

        # Create DB records and run existing pipeline (synchronously)
        video_id = ex("""INSERT INTO videos(filename,source_path,source_type,duration_s,width,height,fps,codec,size_bytes,status,created_at,meta_json)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (video_info.get("filename"), str(src), source_type, video_info.get("duration_s"), video_info.get("width"),
                       video_info.get("height"), video_info.get("fps"), video_info.get("vcodec"), video_info.get("size_bytes"), "new", now(), json.dumps((video_info.get("probe") or {}).get("raw"))))
        job_id = ex("INSERT INTO jobs(video_id,kind,status,progress,stage,message,cancel_requested,created_at,preference) VALUES (?,?,?,?,?,?,?,?,?)",
                    (video_id, "pipeline", "queued", 0, "queued", f"Validation run {run_id}", 0, now(), preference))
        report["video_id"] = video_id
        report["job_id"] = job_id

        sampler.start()
        t0 = time.perf_counter()
        result = run_pipeline(job_id, metrics=metrics)
        total_s = round(time.perf_counter() - t0, 3)
        sampler.stop()

        report["status"] = "completed"
        report["total_duration_s"] = total_s
        report["stage_timings_s"] = metrics.get("stage_timings_s", {})
        report["resource_usage"] = sampler.summary()
        report["resource_usage"]["samples"] = sampler.samples[-120:]  # cap
        report["result_summary"] = metrics.get("result_summary")

        # Collect evaluations
        trow = q1("SELECT * FROM transcripts WHERE job_id=? ORDER BY id DESC LIMIT 1", (job_id,))
        report["transcription"] = {
            "configured_model": settings.whisper_model,
            "model": (trow or {}).get("model"),
            "is_mock": bool((trow or {}).get("is_mock")),
            "language": (trow or {}).get("language"),
            "text_length": len(((trow or {}).get("text") or "")),
            "srt_path": (trow or {}).get("srt_path"),
            "json_path": (trow or {}).get("json_path"),
            "timestamp_source": "mock/estimated" if (trow or {}).get("is_mock") else "whisper_model_timestamps",
            "fallback_reason": None,
        }
        if trow and trow.get("json_path") and Path(trow["json_path"]).exists():
            tj = json.loads(Path(trow["json_path"]).read_text(encoding="utf-8"))
            segs = tj.get("segments") or []
            words = sum(len(s.get("words") or []) for s in segs)
            report["transcription"].update({
                "segment_count": len(segs),
                "word_count": words,
                "has_word_timestamps": any((s.get("words") or []) for s in segs),
                "fallback_reason": tj.get("fallback_reason"),
            })
        scenes = q("SELECT * FROM scenes WHERE job_id=? ORDER BY start_s ASC", (job_id,))
        report["scene_visual"] = {
            "scene_count": len(scenes),
            "scenes": [{"start_s": s.get("start_s"), "end_s": s.get("end_s")} for s in scenes[:200]],
            "visual": (result or {}).get("visual"),
        }
        # Audio measurements from clip handoff? pipeline stores visual but audio is per-clip in handoff; collect from first clip handoff
        report["audio"] = {"note": "Per-clip measured audio is stored in handoff audio_analysis.json (ffmpeg volumedetect/silencedetect)."}
        report["clip_evaluation"] = _collect_clip_eval(video_id, job_id)
        report["pipeline_warnings"] = _collect_warnings(job_id)
        report["output_manifest"] = _collect_output_manifest(video_id, job_id, video_info)
        report["disk_after"] = disk_info()
        report["temp_storage_mb"] = _bytes_to_mb(_dir_size(sub("tmp")))
        report["output_storage_mb"] = _bytes_to_mb(report["output_manifest"]["total_bytes"])

    except Exception as e:
        sampler.stop()
        report["status"] = "failed"
        report["error"] = str(e)
        report["traceback"] = traceback.format_exc()[-4000:]
        report["stage_timings_s"] = metrics.get("stage_timings_s", {})
        report["resource_usage"] = sampler.summary()
        report["pipeline_warnings"] = _collect_warnings(job_id) if job_id else []
        report["disk_after"] = disk_info()
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        # always write reports
        _write_reports(run_dir, report)
    return report


def _write_reports(run_dir: Path, report: dict):
    (run_dir / "validation_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (run_dir / "stage_timings.json").write_text(json.dumps(report.get("stage_timings_s", {}), indent=2), encoding="utf-8")
    (run_dir / "resource_usage.json").write_text(json.dumps(report.get("resource_usage", {}), indent=2, default=str), encoding="utf-8")
    (run_dir / "pipeline_warnings.json").write_text(json.dumps(report.get("pipeline_warnings", []), indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (run_dir / "output_manifest.json").write_text(json.dumps(report.get("output_manifest", {}), indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (run_dir / "validation_report.md").write_text(_render_md(report), encoding="utf-8")


def _render_md(r: dict) -> str:
    v = r.get("video") or {}
    t = r.get("transcription") or {}
    sv = r.get("scene_visual") or {}
    ce = r.get("clip_evaluation") or {}
    lines = []
    lines += [f"# Validation Report — {r.get('run_id')}", ""]
    lines += [f"- Status: **{r.get('status')}**", f"- Synthetic: {r.get('synthetic')}", f"- Started: {r.get('started_at')}", f"- Finished: {r.get('finished_at')}", f"- Total duration: {r.get('total_duration_s')} s", ""]
    lines += ["## Video", f"- File: {v.get('filename')}", f"- Size: {v.get('size_mb')} MB", f"- Duration: {v.get('duration_s')} s", f"- Resolution: {v.get('width')}x{v.get('height')}", f"- FPS: {v.get('fps')}", f"- Video codec: {v.get('vcodec')}", f"- Audio codec: {v.get('acodec')}", f"- Aspect ratio: {v.get('aspect_ratio')}", ""]
    lines += ["## Transcription", f"- Model: {t.get('model')}", f"- Is mock/estimated: {t.get('is_mock')}", f"- Timestamp source: {t.get('timestamp_source')}", f"- Language: {t.get('language')}", f"- Segments: {t.get('segment_count')}", f"- Words: {t.get('word_count')}", f"- Word timestamps present: {t.get('has_word_timestamps')}", ""]
    lines += ["## Scenes / Visual", f"- Scene count: {sv.get('scene_count')}", f"- Visual measured: {((sv.get('visual') or {}).get('measured'))}", ""]
    lines += ["## Clips", f"- Candidates/clips generated: {ce.get('count')}"]
    for c in (ce.get('clips') or []):
        lines.append(f"- Clip {c.get('idx')}: {c.get('start_s')}-{c.get('end_s')}s score={c.get('score')} conf={c.get('confidence')} hook={c.get('hook_type')} mock={c.get('is_mock_transcript')}")
    lines += ["", "## Stage timings (s)", "```json", json.dumps(r.get('stage_timings_s', {}), indent=2), "```", ""]
    ru = r.get('resource_usage') or {}
    lines += ["## Resource usage", f"- Peak RSS MB: {ru.get('peak_rss_mb')}", f"- Peak VMS MB: {ru.get('peak_vms_mb')}", f"- CPU avg %: {ru.get('cpu_percent_avg')}", f"- CPU max %: {ru.get('cpu_percent_max')}", f"- Sample count: {ru.get('samples_count')}", f"- CPU available: {(ru.get('available') or {}).get('cpu_percent')}", ""]
    lines += ["## Storage", f"- Disk before: {r.get('disk_before')}", f"- Disk after: {r.get('disk_after')}", f"- Temp MB: {r.get('temp_storage_mb')}", f"- Output MB: {r.get('output_storage_mb')}", ""]
    if r.get('error'):
        lines += ["## Error", "```", str(r.get('error')), "```", ""]
    warns = r.get('pipeline_warnings') or []
    lines += [f"## Pipeline warnings/errors ({len(warns)})"]
    for w in warns[:50]:
        lines.append(f"- [{w.get('level')}] {w.get('message')}")
    lines += ["", "## Notes", "- This report is local validation evidence. It does not claim virality/semantic correctness.", "- Real-media runs require >=30GB free disk and explicit user-provided source.", ""]
    return "\n".join(lines)
