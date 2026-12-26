from __future__ import annotations
from pathlib import Path
from .intelligence.select import build_candidates as _build_candidates


def detect_scenes(video_path: Path, max_scenes: int = 50) -> list[dict]:
    try:
        from scenedetect import open_video, SceneManager
        from scenedetect.detectors import ContentDetector
        video = open_video(str(video_path))
        sm = SceneManager()
        sm.add_detector(ContentDetector())
        sm.detect_scenes(video)
        scenes = []
        for s in sm.get_scene_list():
            scenes.append({"start": round(s[0].get_seconds(), 3), "end": round(s[1].get_seconds(), 3)})
            if len(scenes) >= max_scenes:
                break
        return scenes
    except Exception:
        return []


def build_candidates(duration_s: float, scenes: list[dict], segments: list[dict], min_s: int, max_s: int, target_s: int,
                     preference: str = "general", is_mock_transcript: bool = False, semantic_hints: dict | None = None, visual: dict | None = None,
                     transcript_reliability: dict | None = None) -> dict:
    """Return {candidates, excluded, preference, is_mock_transcript}. Backward-compatible caller can read ['candidates']."""
    return _build_candidates(duration_s, scenes, segments, min_s, max_s, target_s,
                             preference=preference, is_mock_transcript=is_mock_transcript, semantic_hints=semantic_hints, visual=visual,
                             transcript_reliability=transcript_reliability)
