from __future__ import annotations
import json, shutil
from pathlib import Path
from .subtitles import build_cues, write_srt, write_ass, recommend_preset
from .editing import recommend_crop, analyze_audio, build_editing_recommendations, build_edit_instructions_md
from .ffmpeg import run


def _thumb(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    # grab a frame near 1s (or 0)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1", "-i", str(src), "-frames:v", "1", "-vf", "scale=720:-2", str(dst)]
    r = run(cmd, timeout=60)
    if r.returncode != 0 or not dst.exists():
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-frames:v", "1", str(dst)], timeout=60)


def make_handoff_package(clip_dir: Path, clip: dict, video: dict, transcript_segments: list[dict], *, visual: dict | None = None, preference: str = "general") -> Path:
    pkg = clip_dir / "capcut_handoff"
    pkg.mkdir(parents=True, exist_ok=True)
    main = clip_dir / "clip_source.mp4"
    preview = Path(clip["preview_path"]) if clip.get("preview_path") and Path(clip["preview_path"]).exists() else None
    if main.exists():
        src_for_media = main
    elif preview and preview.exists():
        shutil.copy2(preview, main)
        src_for_media = main
    else:
        src_for_media = main

    start, end = float(clip["start_s"]), float(clip["end_s"])
    clip_segs = []
    for seg in transcript_segments:
        s = float(seg.get("start", 0)); e = float(seg.get("end", 0))
        if e < start or s > end:
            continue
        clip_segs.append({
            "start": max(0.0, s - start),
            "end": max(0.1, min(end, e) - start),
            "text": seg.get("text", ""),
            "words": [
                {"start": max(0.0, float(w.get("start", 0)) - start), "end": max(0.05, float(w.get("end", 0)) - start), "word": w.get("word", "")}
                for w in (seg.get("words") or [])
                if float(w.get("end", 0)) >= start and float(w.get("start", 0)) <= end
            ],
        })
    if not clip_segs:
        clip_segs = [{"start": 0.0, "end": max(0.1, end - start), "text": clip.get("text", "") or "Clip segment", "words": []}]

    # Subtitles (SRT + ASS)
    cues = build_cues(clip_segs, max_words=7, max_lines=2, max_chars=42)
    preset_key = recommend_preset(preference)
    write_srt(cues, pkg / "subtitles.srt")
    write_ass(cues, pkg / "subtitles.ass", preset_key=preset_key, title=f"Clip {clip.get('idx')}")

    # Audio analysis (measured)
    audio = analyze_audio(src_for_media) if src_for_media.exists() else {"available": False, "measured": {}, "heuristics": {}, "notes": ["source missing"]}

    # Crop + editing recommendations
    crop = recommend_crop(video, visual)
    recs = build_editing_recommendations(clip=clip, segments=clip_segs, visual=visual, audio=audio, preference=preference)

    # Thumbnail
    try:
        if src_for_media.exists():
            _thumb(src_for_media, pkg / "thumbnail.jpg")
    except Exception:
        pass

    meta = {
        "video": {"id": video.get("id"), "filename": video.get("filename"), "width": video.get("width"), "height": video.get("height")},
        "clip": {k: clip.get(k) for k in ("idx","start_s","end_s","duration_s","score","overall_score","confidence","hook_type","reason","explanation","title","description","hashtags")},
        "preference": preference,
        "subtitle": {"preset": preset_key, "preset_name": preset_key, "cues": len(cues), "srt": "subtitles.srt", "ass": "subtitles.ass", "note": "Timing from Whisper segments/word timestamps when available; styling is a preset recommendation."},
        "export_targets": [
            {"name":"TikTok/Reels/Shorts","aspect":"9:16","size":"1080x1920"},
            {"name":"Square","aspect":"1:1","size":"1080x1080"},
            {"name":"Landscape","aspect":"16:9","size":"1920x1080"},
        ],
        "files": ["clip_source.mp4","preview.mp4","subtitles.srt","subtitles.ass","metadata.json","edit_instructions.md","editing_recommendations.json","crop_recommendations.json","audio_analysis.json","thumbnail.jpg"],
    }
    (pkg / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (pkg / "editing_recommendations.json").write_text(json.dumps(recs, indent=2, ensure_ascii=False), encoding="utf-8")
    (pkg / "crop_recommendations.json").write_text(json.dumps(crop, indent=2, ensure_ascii=False), encoding="utf-8")
    (pkg / "audio_analysis.json").write_text(json.dumps(audio, indent=2, ensure_ascii=False), encoding="utf-8")
    (pkg / "edit_instructions.md").write_text(build_edit_instructions_md(clip=clip, video=video, preference=preference, preset_key=preset_key, crop=crop, audio=audio, recs=recs), encoding="utf-8")
    # copy source + preview into package (self-contained handoff)
    if main.exists():
        shutil.copy2(main, pkg / "clip_source.mp4")
    prev = clip_dir / "preview.mp4"
    if prev.exists():
        shutil.copy2(prev, pkg / "preview.mp4")
    return pkg
