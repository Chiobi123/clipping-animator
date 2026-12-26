from __future__ import annotations
import json
from pathlib import Path
from .ffmpeg import run

PRESETS = {
    "podcast": {"pacing": "moderate", "captions": "podcast", "zoom": "minimal", "music": "none/subtle"},
    "educational": {"pacing": "clear", "captions": "educational", "zoom": "light", "music": "subtle"},
    "motivational": {"pacing": "tight", "captions": "bold_social", "zoom": "moderate", "music": "uplifting low"},
    "documentary": {"pacing": "natural", "captions": "clean", "zoom": "minimal", "music": "ambient low"},
    "interview": {"pacing": "natural", "captions": "podcast", "zoom": "minimal", "music": "none"},
    "business": {"pacing": "tight", "captions": "clean", "zoom": "light", "music": "subtle"},
    "entertainment": {"pacing": "fast", "captions": "bold_social", "zoom": "active", "music": "energetic low"},
    "storytelling": {"pacing": "natural", "captions": "cinematic", "zoom": "light", "music": "ambient"},
    "general": {"pacing": "balanced", "captions": "clean", "zoom": "light", "music": "optional subtle"},
}


def recommend_crop(video_info: dict | None, visual: dict | None) -> dict:
    """Heuristic crop recommendation (no face tracking)."""
    w = (video_info or {}).get("width") or 0
    h = (video_info or {}).get("height") or 0
    orientation = "portrait" if h > w * 1.1 else "landscape" if w > h * 1.1 else "square"
    v = visual or {}
    m = v.get("measured", {}) if v.get("available") else {}
    motion = m.get("avg_motion")
    rec = {
        "mode": "heuristic",
        "source_orientation": orientation,
        "confidence": "low",
        "recommended_9x16": "center_crop",
        "recommended_1x1": "center_crop",
        "recommended_16x9": "source_or_letterbox",
        "notes": [],
        "manual_adjustment": "In CapCut, use Crop/Auto reframe manually if subject is off-center. Verify framing before export.",
    }
    if orientation == "portrait":
        rec["recommended_9x16"] = "minimal_crop_or_pad"
        rec["confidence"] = "medium"
        rec["notes"].append("Source is already portrait; 9:16 usually needs little/no crop.")
    elif orientation == "square":
        rec["recommended_9x16"] = "center_crop_with_top_bottom_padding_or_crop"
        rec["notes"].append("Square source: center crop may cut sides/top; check subject.")
    else:
        rec["notes"].append("Landscape source: center crop is a safe default but may miss off-center subjects.")
    if motion is not None and motion < 1.5:
        rec["notes"].append("Low visual motion (measured) — static framing likely acceptable.")
    if motion is not None and motion >= 10:
        rec["notes"].append("High visual motion (measured) — review reframing; action may leave center.")
    if not v.get("available"):
        rec["notes"].append("No visual analysis available; using conservative center-crop recommendation.")
    rec["measured_visual"] = {"avg_motion": motion, "black_frame_ratio": m.get("black_frame_ratio"), "orientation": m.get("orientation")}
    return rec


def analyze_audio(path: Path) -> dict:
    """Measured audio properties via ffmpeg/volumedetect/silencedetect (best-effort)."""
    out = {"available": False, "measured": {}, "heuristics": {}, "notes": []}
    # volumedetect
    r = run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], timeout=120)
    txt = (r.stderr or "") + (r.stdout or "")
    if r.returncode != 0 and "No such file" in txt:
        out["notes"].append("Audio analysis failed: file missing")
        return out
    def _grab(key):
        import re
        m = re.search(rf"{re.escape(key)}:\s*([-0-9.]+)", txt)
        return float(m.group(1)) if m else None
    mean = _grab("mean_volume")
    maxv = _grab("max_volume")
    # silencedetect
    rs = run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-35dB:d=0.8", "-f", "null", "-"], timeout=120)
    stxt = (rs.stderr or "") + (rs.stdout or "")
    import re
    silences = []
    for m in re.finditer(r"silence_duration:\s*([0-9.]+)", stxt):
        try: silences.append(float(m.group(1)))
        except Exception: pass
    measured = {
        "mean_volume_db": mean,
        "max_volume_db": maxv,
        "silence_intervals_count": len(silences),
        "longest_silence_s": round(max(silences), 2) if silences else 0.0,
    }
    out["available"] = mean is not None or maxv is not None or len(silences) > 0
    out["measured"] = measured
    # heuristics
    heur = {}
    if mean is not None:
        heur["likely_quiet"] = mean < -28
        heur["likely_loud"] = mean > -12
    if maxv is not None:
        heur["may_clip_or_hot"] = maxv > -1.0
    heur["has_long_silence"] = (measured["longest_silence_s"] >= 1.5)
    out["heuristics"] = heur
    out["notes"].append("Measured with ffmpeg volumedetect/silencedetect; quality labels are heuristic.")
    return out


def build_editing_recommendations(*, clip: dict, segments: list[dict], visual: dict | None, audio: dict | None, preference: str) -> dict:
    pref = (preference or "general").lower()
    profile = PRESETS.get(pref, PRESETS["general"])
    start = float(clip.get("start_s", 0)); end = float(clip.get("end_s", start))
    dur = max(0.1, end - start)
    text = (clip.get("text") or clip.get("transcript_excerpt") or "").strip()
    words = text.split()
    recs = []

    def add(ts, rec, reason, confidence, mode="manual"):
        recs.append({"timestamp": ts, "recommendation": rec, "reason": reason, "confidence": confidence, "mode": mode})

    # Opening
    add("0.0-2.0", "Tighten opening to strongest hook.", "First 1-2s drive retention; remove preamble if present.", "medium")
    if len(words) < 8:
        add("0.0-1.5", "Add a short intro caption/title card.", "Clip has little opening transcript context.", "low")
    add("0.0-3.0", "Remove unnecessary pause before first spoken word if present.", "Silent openings reduce watch-through.", "medium")

    # Pacing
    silences = ((audio or {}).get("measured") or {}).get("silence_intervals_count", 0)
    longest = ((audio or {}).get("measured") or {}).get("longest_silence_s", 0)
    if silences > 0 or longest >= 1.0:
        add("throughout", "Trim long pauses/silence.", f"Measured silence intervals={silences}, longest={longest}s (ffmpeg silencedetect).", "high" if longest >= 1.5 else "medium")
    if dur > 45:
        add("throughout", "Consider jump cuts for slow sections.", "Clip is long; pacing may drift.", "medium")
    add("middle", "Do not cut mid-sentence; keep key explanation intact.", "Context completeness matters for standalone value.", "high")

    # Visual treatment
    m = ((visual or {}).get("measured") or {}) if (visual or {}).get("available") else {}
    if m.get("scene_change_count", 0) >= 2:
        add("scene changes", "Align cuts/zoom with scene changes.", f"Measured scene_change_count={m.get('scene_change_count')}.", "medium")
    if m.get("avg_motion", 0) >= 8:
        add("high-motion moments", "Use light zoom/emphasis only where subject remains framed.", "Measured motion is high; aggressive zoom may lose subject.", "low")
    add("key statements", "Add subtle visual emphasis on key statements (zoom/caption highlight).", "Supports comprehension; avoid over-editing.", "low")
    if pref in ("educational", "business", "documentary"):
        add("as needed", "Consider B-roll only if it clarifies the spoken point.", "Profile favors clarity over flashy edits.", "low")

    # Ending
    add(f"{max(0,dur-2):.1f}-{dur:.1f}", "End on a complete sentence/takeaway; trim trailing silence.", "Ending quality affects standalone clip.", "high")
    if pref in ("motivational", "educational", "business"):
        add(f"{max(0,dur-3):.1f}-{dur:.1f}", "Optional takeaway caption on final line.", "Profile benefits from clear conclusion.", "low")

    # Engagement
    add("hook text", "Highlight important keywords in captions where helpful.", "Improves scan comprehension on social feeds.", "low")
    if pref in ("bold_social", "entertainment") or pref in ("motivational","entertainment"):
        add("0.0-1.0", "Consider a short on-screen title/hook.", "Profile favors immediate attention.", "low")

    # Audio
    mean_v = ((audio or {}).get("measured") or {}).get("mean_volume_db")
    if mean_v is not None and mean_v < -28:
        add("audio", "Normalize/lift speech loudness.", f"Measured mean volume {mean_v} dB (quiet).", "high")
    if ((audio or {}).get("heuristics") or {}).get("may_clip_or_hot"):
        add("audio", "Reduce peaks/limit audio.", "Measured max volume near/above 0 dB.", "high")
    add("music/sfx", "If adding music/SFX, keep under speech and get approval before final export.", "No copyrighted assets auto-added; speech clarity priority.", "high", mode="manual")

    return {
        "profile": pref,
        "profile_defaults": profile,
        "recommendations": recs,
        "notes": [
            "Recommendations are heuristic/editing guidance, not automatic creative edits.",
            "No CapCut internal automation; apply manually in CapCut Desktop.",
        ],
    }


def build_edit_instructions_md(*, clip: dict, video: dict, preference: str, preset_key: str, crop: dict, audio: dict, recs: dict, qa_note: str = "") -> str:
    start, end = float(clip.get("start_s", 0)), float(clip.get("end_s", 0))
    return f"""# CapCut Handoff v2 — Clip {clip.get('idx')}
## What this clip is about
- Original video: {video.get('filename')}
- Window: {start:.2f}s → {end:.2f}s ({clip.get('duration_s', end-start):.2f}s)
- Preference/profile: {preference}
- Selection reason: {clip.get('reason','')}
- Explanation: {clip.get('explanation','')}

## Suggested metadata
- Title: {clip.get('title','')}
- Description: {clip.get('description','')}
- Hashtags: {' '.join(clip.get('hashtags') or [])}

## Recommended editing style
- Subtitle preset: {preset_key}
- Pacing: {recs.get('profile_defaults',{}).get('pacing')}
- Visual emphasis: {recs.get('profile_defaults',{}).get('zoom')}
- Audio/music guidance: {recs.get('profile_defaults',{}).get('music')}

## Crop / aspect ratio (heuristic)
- 9:16: {crop.get('recommended_9x16')} (confidence {crop.get('confidence')})
- 1:1: {crop.get('recommended_1x1')}
- 16:9: {crop.get('recommended_16x9')}
- Manual note: {crop.get('manual_adjustment')}

## Audio (measured where available)
- mean_volume_db: {((audio.get('measured') or {}).get('mean_volume_db'))}
- max_volume_db: {((audio.get('measured') or {}).get('max_volume_db'))}
- silence_intervals_count: {((audio.get('measured') or {}).get('silence_intervals_count'))}
- longest_silence_s: {((audio.get('measured') or {}).get('longest_silence_s'))}

## Editing steps (manual, CapCut Desktop)
1. Create a new CapCut project and import `clip_source.mp4` (or aspect-specific render).
2. Import `subtitles.srt` or use `subtitles.ass` for styled reference; style/animate captions in CapCut.
3. Trim opening to the hook (first 1-2s). Keep ending complete.
4. Apply crop/aspect per recommendation; verify subject framing manually.
5. Use `editing_recommendations.json` timestamps for cuts/zoom/caption emphasis.
6. Adjust audio loudness/noise only if needed; keep speech clear. Do not add copyrighted music without rights/approval.
7. Export final render (H.264 MP4). Recommended: 9:16 1080x1920 for Shorts/Reels/TikTok.
8. Import final render into app Review & Approval. Only explicitly approved final render is publishing-eligible.

## Export QA note
{qa_note or 'After export, run QA check in the app (ffprobe/ffmpeg checks) before approval.'}

## Safety
- No CapCut internal files modified. No draft JSON automation. Originals and approved exports are never deleted.
"""
