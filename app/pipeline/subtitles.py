from __future__ import annotations
import re
from pathlib import Path

PRESETS = {
    "clean": {"name": "Clean professional", "font": "Arial", "size": 48, "primary": "&H00FFFFFF", "outline": "&H00000000", "back": "&H64000000", "bold": 0, "italic": 0, "outline_w": 2, "shadow": 0, "alignment": 2, "margin_v": 45},
    "podcast": {"name": "Podcast", "font": "Arial", "size": 46, "primary": "&H00FFFFFF", "outline": "&H00000000", "back": "&H80000000", "bold": 0, "italic": 0, "outline_w": 2, "shadow": 1, "alignment": 2, "margin_v": 55},
    "educational": {"name": "Educational", "font": "Arial", "size": 46, "primary": "&H00FFFFFF", "outline": "&H00333333", "back": "&H64000000", "bold": 0, "italic": 0, "outline_w": 2, "shadow": 0, "alignment": 2, "margin_v": 50},
    "bold_social": {"name": "Bold social media", "font": "Arial Black", "size": 56, "primary": "&H00FFFFFF", "outline": "&H00000000", "back": "&H00000000", "bold": 1, "italic": 0, "outline_w": 3, "shadow": 0, "alignment": 2, "margin_v": 70},
    "minimal": {"name": "Minimal", "font": "Arial", "size": 42, "primary": "&H00FFFFFF", "outline": "&H00000000", "back": "&H00000000", "bold": 0, "italic": 0, "outline_w": 1, "shadow": 0, "alignment": 2, "margin_v": 40},
    "cinematic": {"name": "Cinematic", "font": "Georgia", "size": 44, "primary": "&H00F0F0F0", "outline": "&H00000000", "back": "&H00000000", "bold": 0, "italic": 0, "outline_w": 1, "shadow": 1, "alignment": 2, "margin_v": 45},
}

PREFERENCE_PRESET = {
    "podcast": "podcast", "educational": "educational", "interview": "podcast", "documentary": "clean",
    "business": "clean", "motivational": "bold_social", "entertainment": "bold_social", "storytelling": "cinematic", "general": "clean",
}


def recommend_preset(preference: str) -> str:
    return PREFERENCE_PRESET.get((preference or "general").lower(), "clean")


def _fmt_srt(s: float) -> str:
    s = max(0, s)
    h = int(s // 3600); m = int((s % 3600) // 60); sec = int(s % 60); ms = int((s - int(s)) * 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def _fmt_ass(s: float) -> str:
    s = max(0, s)
    h = int(s // 3600); m = int((s % 3600) // 60); sec = s % 60
    return f"{h}:{m:02d}:{sec:05.2f}"


def _clean_text(t: str) -> str:
    t = (t or "").replace("\n", " ").strip()
    t = re.sub(r"\s+", " ", t)
    return t


def _punctuate(t: str) -> str:
    t = _clean_text(t)
    if not t:
        return t
    # capitalize first letter
    t = t[0].upper() + t[1:] if len(t) > 1 else t.upper()
    # avoid duplicate punctuation
    t = re.sub(r"([!?.,]){2,}$", r"\1", t)
    return t


def _words_from_segments(segments: list[dict]) -> list[dict]:
    words = []
    for seg in segments:
        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                tok = _clean_text(w.get("word", ""))
                if not tok:
                    continue
                words.append({"start": float(w.get("start", seg.get("start", 0))), "end": float(w.get("end", seg.get("end", 0))), "word": tok})
        else:
            # fallback: split segment text evenly
            text = _clean_text(seg.get("text", ""))
            toks = [t for t in text.split(" ") if t]
            if not toks:
                continue
            st = float(seg.get("start", 0)); en = float(seg.get("end", st + 1))
            step = max(0.05, (en - st) / max(1, len(toks)))
            for i, tok in enumerate(toks):
                ws = st + i * step
                we = min(en, ws + step)
                words.append({"start": ws, "end": we, "word": tok})
    return words


def build_cues(segments: list[dict], max_words: int = 7, max_lines: int = 2, max_chars: int = 42, min_dur: float = 0.8, max_dur: float = 4.0) -> list[dict]:
    """Build subtitle cues from Whisper segments/word timestamps (or fallback)."""
    words = _words_from_segments(segments)
    cues = []
    if not words:
        # fallback to segment-level
        for seg in segments:
            t = _punctuate(seg.get("text", ""))
            if not t:
                continue
            cues.append({"start": float(seg.get("start", 0)), "end": float(seg.get("end", 0)), "text": t})
        return cues

    cur = []
    cur_start = None
    def flush(force=False):
        nonlocal cur, cur_start
        if not cur:
            return
        text = _punctuate(" ".join(w["word"] for w in cur))
        end = float(cur[-1]["end"])
        start = float(cur_start if cur_start is not None else cur[0]["start"])
        # enforce min/max duration
        if end - start < min_dur:
            end = start + min_dur
        if end - start > max_dur and len(cur) > 3:
            # split in half
            mid = len(cur) // 2
            a = cur[:mid]; b = cur[mid:]
            a_end = max(float(a[0]["start"]) + 0.3, float(a[-1]["end"]))
            cues.append({"start": float(a[0]["start"]), "end": a_end, "text": _punctuate(" ".join(w["word"] for w in a))})
            cur = b
            cur_start = float(b[0]["start"])
            # continue accumulating remainder (don't force-flush with bad timing)
            return
        cues.append({"start": start, "end": end, "text": text})
        cur = []
        cur_start = None

    for w in words:
        if cur_start is None:
            cur_start = float(w["start"])
        cur.append(w)
        text = " ".join(x["word"] for x in cur)
        dur = float(w["end"]) - float(cur_start)
        ends_sentence = bool(re.search(r'[.!?]$', w["word"]))
        too_many_words = len(cur) >= max_words * max_lines
        too_long = len(text) >= max_chars * max_lines
        long_enough = dur >= max_dur
        if ends_sentence and len(cur) >= 3:
            flush()
        elif too_many_words or too_long or long_enough:
            flush()
    flush()
    # fix overlaps / tiny gaps / long cues
    fixed = []
    for i, c in enumerate(cues):
        s = max(0.0, float(c["start"]))
        e = max(s + 0.3, float(c["end"]))
        text = _clean_text(c.get("text", ""))
        # hard cap duration for readability
        if e - s > 6.0:
            e = s + 6.0
        if fixed and s < fixed[-1]["end"] - 0.01:
            fixed[-1]["end"] = round(max(fixed[-1]["start"] + 0.3, s - 0.03), 3)
        fixed.append({"start": round(s, 3), "end": round(e, 3), "text": text})
    # second pass overlap guard
    for i in range(1, len(fixed)):
        if fixed[i]["start"] < fixed[i-1]["end"]:
            fixed[i]["start"] = round(fixed[i-1]["end"] + 0.02, 3)
            if fixed[i]["end"] <= fixed[i]["start"]:
                fixed[i]["end"] = round(fixed[i]["start"] + 0.5, 3)
    return fixed


def write_srt(cues: list[dict], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, c in enumerate(cues, 1):
        lines.append(str(i))
        lines.append(f"{_fmt_srt(c['start'])} --> {_fmt_srt(c['end'])}")
        lines.append(_clean_text(c.get("text", "")))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _ass_escape(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def write_ass(cues: list[dict], path: Path, preset_key: str = "clean", title: str = "Clip Subtitles") -> Path:
    p = PRESETS.get(preset_key, PRESETS["clean"])
    path.parent.mkdir(parents=True, exist_ok=True)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
Title: {title}

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,{p['font']},{p['size']},{p['primary']},&H000000FF,{p['outline']},{p['back']},{p['bold']},{p['italic']},0,0,100,100,0,0,3,{p['outline_w']},{p['shadow']},{p['alignment']},80,80,{p['margin_v']},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines = [header]
    for c in cues:
        txt = _ass_escape(_clean_text(c.get("text", "")))
        lines.append(f"Dialogue: 0,{_fmt_ass(c['start'])},{_fmt_ass(c['end'])},Default,,0,0,0,,{txt}")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
