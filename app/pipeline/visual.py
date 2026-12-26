from __future__ import annotations
from pathlib import Path
import cv2


def analyze_visual(video_path: Path, sample_every_s: float = 1.0, max_samples: int = 120) -> dict:
    """Measured visual signals using OpenCV frame sampling. No ML models."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {"available": False, "error": "Could not open video"}
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    duration = frame_count / fps if fps else 0.0

    step = max(1, int(fps * sample_every_s))
    samples = 0
    idx = 0
    prev_gray = None
    brightness = []
    motion = []
    black_frames = 0
    scene_changes = 0

    while samples < max_samples:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        b = float(gray.mean())
        brightness.append(b)
        if b < 12:
            black_frames += 1
        if prev_gray is not None:
            diff = float(cv2.absdiff(prev_gray, gray).mean())
            motion.append(diff)
            if diff > 28:
                scene_changes += 1
        prev_gray = gray
        samples += 1
        idx += step
        if frame_count and idx >= frame_count:
            break

    cap.release()
    if not samples:
        return {"available": False, "error": "No frames sampled", "width": width, "height": height}

    avg_brightness = sum(brightness) / len(brightness)
    avg_motion = sum(motion) / len(motion) if motion else 0.0
    motion_var = (sum((m - avg_motion) ** 2 for m in motion) / len(motion)) if motion else 0.0
    black_ratio = black_frames / samples
    orientation = "portrait" if height > width * 1.1 else "landscape" if width > height * 1.1 else "square"
    aspect_ratio = round(width / height, 3) if height else None

    # simple heuristic labels (separate from measured values)
    if avg_motion < 1.5:
        activity = "mostly_static"
    elif avg_motion < 6:
        activity = "low_motion"
    elif avg_motion < 15:
        activity = "moderate_motion"
    else:
        activity = "high_motion"

    return {
        "available": True,
        "measured": {
            "samples": samples,
            "duration_s": round(duration, 3),
            "width": width,
            "height": height,
            "aspect_ratio": aspect_ratio,
            "orientation": orientation,
            "avg_brightness": round(avg_brightness, 2),
            "avg_motion": round(avg_motion, 3),
            "motion_variance": round(motion_var, 3),
            "black_frame_ratio": round(black_ratio, 3),
            "scene_change_count": scene_changes,
            "scene_change_rate_per_min": round((scene_changes / (duration / 60)) if duration > 0 else 0.0, 2),
        },
        "heuristic": {
            "activity_level": activity,
            "is_dark": avg_brightness < 35,
            "has_black_frames": black_ratio > 0.1,
            "visually_dynamic": avg_motion >= 6 or scene_changes >= 2,
            "portrait_suitable_for_shorts": orientation == "portrait" or orientation == "square",
        },
        "note": "Measured signals from sampled frames; heuristics are simple thresholds, not content understanding.",
    }
