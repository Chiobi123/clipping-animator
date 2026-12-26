from __future__ import annotations
import json
import time as _time
from contextlib import contextmanager
from pathlib import Path
from ..db import q1, ex, exmany, now, log, get_setting
from ..config import settings
from .storage import sub, has_space_for_real_job
from ..pipeline.ffmpeg import ffprobe_info, cut_clip, extract_audio, make_preview
from ..pipeline.transcribe import transcribe, write_srt
from ..pipeline.analyze import detect_scenes, build_candidates
from ..pipeline.metadata import generate_metadata
from ..pipeline.handoff import make_handoff_package
from ..pipeline.visual import analyze_visual
from ..pipeline.intelligence.ollama_semantic import semantic_hint, ollama_available

@contextmanager
def _stage_timer(metrics: dict | None, name: str):
    t0 = _time.perf_counter()
    try:
        yield
    finally:
        if metrics is not None:
            metrics.setdefault('stage_timings_s', {})[name] = round(_time.perf_counter() - t0, 3)


class Cancelled(Exception):
    pass


def _job(job_id: int) -> dict:
    j = q1("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not j:
        raise RuntimeError("job not found")
    return j


def _check_cancel(job_id: int):
    j = _job(job_id)
    if j["cancel_requested"]:
        raise Cancelled("Cancelled by user")


def _update(job_id: int, **fields):
    if not fields:
        return
    keys = ", ".join([f"{k}=?" for k in fields.keys()])
    vals = list(fields.values()) + [job_id]
    exmany(f"UPDATE jobs SET {keys} WHERE id=?", tuple(vals))


def _progress(job_id: int, progress: float, stage: str, message: str):
    _check_cancel(job_id)
    _update(job_id, progress=progress, stage=stage, message=message)
    log(job_id, "info", f"[{stage}] {message}")


def run_pipeline(job_id: int, metrics: dict | None = None):
    t_total = _time.perf_counter()
    if metrics is not None:
        metrics.setdefault('stage_timings_s', {})
        metrics['started_perf'] = t_total
    job = _job(job_id)
    video = q1("SELECT * FROM videos WHERE id=?", (job["video_id"],))
    if not video:
        raise RuntimeError("video not found")
    _update(job_id, status="running", started_at=now(), progress=1, stage="start", message="Starting")
    log(job_id, "info", f"Pipeline started for video {video['id']} ({video['filename']})")

    is_synthetic = (video.get("source_type") == "synthetic")
    ok, msg = has_space_for_real_job()
    log(job_id, "warn" if not ok else "info", f"Storage check: {msg}")
    if (not ok) and (not is_synthetic):
        raise RuntimeError(msg)

    src = Path(video["source_path"])
    if not src.exists():
        raise RuntimeError(f"Source file missing: {src}")

    _progress(job_id, 10, "probe", "Extracting metadata with ffprobe")
    with _stage_timer(metrics, "probe"):
        info = ffprobe_info(src)
    exmany("UPDATE videos SET duration_s=?, width=?, height=?, fps=?, codec=?, size_bytes=?, status=?, meta_json=? WHERE id=?",
           (info.get("duration_s"), info.get("width"), info.get("height"), info.get("fps"), info.get("vcodec"), info.get("size_bytes"), "processing", json.dumps(info.get("raw")), video["id"]))
    duration = float(info.get("duration_s") or 0.0) or 1.0

    _progress(job_id, 20, "audio", "Extracting audio for transcription")
    audio_path = sub("tmp") / f"job_{job_id}_audio.wav"
    with _stage_timer(metrics, "audio_extract"):
        extract_audio(src, audio_path)

    _progress(job_id, 35, "transcribe", "Transcribing (faster-whisper CPU/int8; mock fallback if model unavailable)")
    with _stage_timer(metrics, "transcribe"):
        t = transcribe(audio_path, duration, settings.whisper_model, settings.whisper_device, settings.whisper_compute_type, allow_download=False, log=lambda m: log(job_id, "info", m))
    reliability = t.get("reliability") or {}
    if t.get("is_mock"):
        log(job_id, "warn", f"Transcription fallback: MOCK used (configured_model={settings.whisper_model}, reason={t.get('fallback_reason','')})")
    if reliability.get("warnings"):
        for w in reliability["warnings"]:
            log(job_id, "warn", f"Transcript reliability: {w}")
    if not t.get("is_mock") and not reliability.get("is_reliable", True):
        log(job_id, "warn", "Transcript marked UNRELIABLE. Transcript-dependent clip scoring/subtitles may be inaccurate. Visual/scene analysis still used where available.")
    t_dir = sub("transcripts") / f"video_{video['id']}"
    t_dir.mkdir(parents=True, exist_ok=True)
    json_path = t_dir / "transcript.json"
    srt_path = t_dir / "transcript.srt"
    json_path.write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding="utf-8")
    write_srt(t["segments"], srt_path)
    ex("INSERT INTO transcripts(video_id,job_id,model,is_mock,language,text,srt_path,json_path,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
       (video["id"], job_id, t.get("model"), 1 if t.get("is_mock") else 0, t.get("language"), t.get("text"), str(srt_path), str(json_path), now()))

    _progress(job_id, 55, "scenes", "Detecting scenes (PySceneDetect)")
    with _stage_timer(metrics, "scene_detect"):
        scenes = detect_scenes(src)
    for sc in scenes:
        ex("INSERT INTO scenes(video_id,job_id,start_s,end_s,score,created_at) VALUES (?,?,?,?,?,?)",
           (video["id"], job_id, sc["start"], sc["end"], sc.get("score"), now()))
    log(job_id, "info", f"Scenes detected: {len(scenes)}")

    _progress(job_id, 58, "visual", "Analyzing visual signals (OpenCV frame sampling)")
    with _stage_timer(metrics, "visual_analysis"):
        visual = analyze_visual(src)
    if visual.get('available'):
        m=visual.get('measured',{})
        log(job_id, "info", f"Visual: samples={m.get('samples')} motion={m.get('avg_motion')} brightness={m.get('avg_brightness')} black_ratio={m.get('black_frame_ratio')}")
    else:
        log(job_id, "warn", f"Visual analysis unavailable: {visual.get('error')}")

    preference = (job.get("preference") or get_setting("default_preference", "general") or "general").lower()
    _progress(job_id, 62, "select", f"Selecting clip candidates (preference={preference})")

    # Optional Ollama semantic hints (bounded, advisory). Never required.
    # One call max (CPU-only 3B can take ~60-120s); skipped on mock/unreliable transcripts.
    semantic_hints = {}
    semantic_meta = {"available": False, "used": False, "reason": "", "model": settings.ollama_model}
    transcript_unreliable = bool(t.get("is_mock")) or not bool((t.get("reliability") or {}).get("is_reliable", True))
    with _stage_timer(metrics, "semantic_hint"):
        try:
            avail, reason = ollama_available(settings.ollama_base_url, settings.ollama_model)
            semantic_meta["available"] = avail
            semantic_meta["reason"] = reason
            if avail and not transcript_unreliable:
                # pick the longest segment text (most context) for a single advisory hint
                segs = [s for s in (t.get("segments") or []) if len((s.get("text") or "").strip()) >= 30]
                pick = max(segs, key=lambda s: len((s.get("text") or "")), default=None)
                if pick:
                    hint = semantic_hint(settings.ollama_base_url, settings.ollama_model, pick.get("text") or "")
                    if hint:
                        semantic_hints[str(pick.get("start"))] = hint
                        semantic_meta["used"] = True
                        semantic_meta["hint"] = hint
                log(job_id, "info", f"Ollama semantic hint: {'used' if semantic_hints else 'none'} ({reason})")
            else:
                why = reason
                if transcript_unreliable: why = f"transcript unreliable/mock ({reason})"
                log(job_id, "info", f"Ollama semantic hints skipped ({why})")
        except Exception as e:
            semantic_meta["error"] = str(e)[:200]
            log(job_id, "warn", f"Ollama semantic hints failed safely: {e}")

    with _stage_timer(metrics, "candidate_select"):
        result_pack = build_candidates(duration, scenes, t["segments"], settings.min_clip_seconds, settings.max_clip_seconds, settings.target_clip_seconds,
                                       preference=preference, is_mock_transcript=bool(t.get("is_mock")), semantic_hints=semantic_hints, visual=visual,
                                       transcript_reliability=reliability)
    candidates = result_pack.get("candidates", [])
    excluded = result_pack.get("excluded", [])
    for exl in excluded:
        log(job_id, "info", f"Excluded candidate {exl.get('start_s')}-{exl.get('end_s')}: {exl.get('reason')} ({exl.get('detail')})")

    if not candidates:
        candidates = [{"idx": 1, "start_s": 0.0, "end_s": min(duration, settings.target_clip_seconds), "duration_s": min(duration, settings.target_clip_seconds),
                       "score": 10.0, "overall_score": 10.0, "reason": "fallback window", "text": t.get("text", "")[:200], "explanation": "Fallback window (no strong candidates).",
                       "confidence": 20.0, "hook_type": "none", "weaknesses": ["Fallback selection"], "dimension_scores": {}, "transcript_excerpt": (t.get("text", "")[:200])}]

    _progress(job_id, 75, "render", "Pre-processing clips with FFmpeg + generating handoff packages")
    clip_rows = []
    with _stage_timer(metrics, "render_and_handoff"):
        for i, cand in enumerate(candidates, 1):
            _check_cancel(job_id)
            cand["idx"] = i
            clip_dir = sub("generated_clips") / f"video_{video['id']}" / f"clip_{i:02d}"
            clip_dir.mkdir(parents=True, exist_ok=True)
            clip_path = clip_dir / "clip_source.mp4"
            preview_path = clip_dir / "preview.mp4"
            cut_clip(src, clip_path, cand["start_s"], cand["end_s"], aspect="source")
            make_preview(clip_path, preview_path)
            for aspect, name in [("9:16", "vertical_9x16.mp4"), ("1:1", "square_1x1.mp4"), ("16:9", "landscape_16x9.mp4")]:
                try:
                    cut_clip(src, clip_dir / name, cand["start_s"], cand["end_s"], aspect=aspect)
                except Exception as e:
                    log(job_id, "warn", f"Aspect render {aspect} failed for clip {i}: {e}")

            # basic render sanity check (duration/streams)
            try:
                out_info = ffprobe_info(clip_path)
                actual_d = float(out_info.get("duration_s") or 0)
                expected_d = max(0.1, float(cand["end_s"]) - float(cand["start_s"]))
                if actual_d <= 0 or not out_info.get("vcodec"):
                    log(job_id, "warn", f"Clip {i} render sanity: missing/invalid output stream")
                elif abs(actual_d - expected_d) > max(2.0, expected_d * 0.25):
                    log(job_id, "warn", f"Clip {i} render duration drift: actual={actual_d:.2f}s expected~={expected_d:.2f}s (keyframe/copy can cause small drift)")
            except Exception as e:
                log(job_id, "warn", f"Clip {i} render sanity check failed: {e}")

            meta = generate_metadata(settings.ollama_base_url, settings.ollama_model, cand.get("text", ""), video["filename"], i)
            cand.update(meta)
            cand["preview_path"] = str(preview_path)
            cand["clip_path"] = str(clip_path)
            cand["transcript_reliability"] = reliability
            handoff_dir = make_handoff_package(clip_dir, cand, video, t["segments"], visual=visual, preference=preference)
            cand["handoff_dir"] = str(handoff_dir)
            clip_srt = clip_dir / "subtitles.srt"
            clip_segs = [s for s in t["segments"] if float(s["end"]) >= cand["start_s"] and float(s["start"]) <= cand["end_s"]]
            norm = [{"start": max(0.0, float(s["start"]) - cand["start_s"]), "end": max(0.1, min(cand["end_s"], float(s["end"])) - cand["start_s"]), "text": s.get("text", "")} for s in clip_segs] or [{"start": 0.0, "end": cand["duration_s"], "text": cand.get("text", "") or "Clip"}]
            write_srt(norm, clip_srt)

            clip_id = ex("""INSERT INTO clips(video_id,job_id,idx,start_s,end_s,duration_s,score,reason,status,preview_path,srt_path,handoff_dir,meta_json,created_at,
                            score_breakdown_json,explanation,confidence,weaknesses_json,hook_type,transcript_excerpt,owner_user_id,version_no)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                         (video["id"], job_id, i, cand["start_s"], cand["end_s"], cand["duration_s"], cand.get("overall_score", cand.get("score")),
                          cand.get("reason"), "generated", str(preview_path), str(clip_srt), str(handoff_dir), json.dumps(cand, ensure_ascii=False), now(),
                          json.dumps(cand.get("dimension_scores", {}), ensure_ascii=False), cand.get("explanation"), cand.get("confidence"),
                          json.dumps(cand.get("weaknesses", []), ensure_ascii=False), cand.get("hook_type"), cand.get("transcript_excerpt"),
                          video.get('owner_user_id'), 1))
            clip_rows.append({"clip_id": clip_id, **cand})
            _progress(job_id, 75 + (i / len(candidates)) * 20, "render", f"Rendered clip {i}/{len(candidates)}")

    try:
        if audio_path.exists():
            audio_path.unlink()
    except Exception:
        pass

    result = {
        "clips": clip_rows,
        "transcript": {"is_mock": t.get("is_mock"), "model": t.get("model"), "segments": len(t["segments"]), "reliability": reliability},
        "scenes": len(scenes),
        "visual": visual,
        "semantic": semantic_meta,
        "excluded": excluded,
        "preference": preference,
        "warnings": (reliability.get("warnings") or []) if not reliability.get("is_reliable", True) else [],
    }
    if metrics is not None:
        metrics['stage_timings_s']['total_pipeline'] = round(_time.perf_counter() - t_total, 3)
        metrics['result_summary'] = {
            'clips': len(clip_rows),
            'scenes': len(scenes),
            'transcript_segments': len(t.get('segments') or []),
            'is_mock_transcript': bool(t.get('is_mock')),
        }
    _update(job_id, status="done", finished_at=now(), progress=100, stage="done", message=f"Done â€” {len(clip_rows)} clips generated", result_json=json.dumps(result, ensure_ascii=False))
    exmany("UPDATE videos SET status=? WHERE id=?", ("ready", video["id"]))
    log(job_id, "info", "Pipeline completed")
    return result
