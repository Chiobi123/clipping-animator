from __future__ import annotations
import subprocess, json, shutil
from pathlib import Path

def run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def ffprobe_info(path: Path) -> dict:
    cmd = ["ffprobe","-v","quiet","-print_format","json","-show_format","-show_streams", str(path)]
    r = run(cmd, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {r.stderr[-500:]}")
    data = json.loads(r.stdout or "{}")
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type")=="video"), {})
    a = next((s for s in streams if s.get("codec_type")=="audio"), {})
    def _f(x):
        try: return float(x)
        except Exception: return None
    fps = None
    fr = v.get("r_frame_rate") or v.get("avg_frame_rate")
    if fr and "/" in fr:
        n,d = fr.split("/",1)
        try:
            fps = float(n)/float(d) if float(d) else None
        except Exception:
            fps = None
    return {
        "duration_s": _f(fmt.get("duration")),
        "size_bytes": int(fmt.get("size")) if fmt.get("size") else None,
        "width": v.get("width"),
        "height": v.get("height"),
        "fps": fps,
        "vcodec": v.get("codec_name"),
        "acodec": a.get("codec_name"),
        "raw": {"format": {k:fmt.get(k) for k in ("duration","size","bit_rate","format_name")}, "video": {k:v.get(k) for k in ("codec_name","width","height","r_frame_rate")}, "audio": {k:a.get(k) for k in ("codec_name","sample_rate","channels")}},
    }

def make_synthetic_video(path: Path, duration: int = 24, size="1280x720") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    # synthetic video with tone changes to create "scenes"/segments
    # creates color segments and beeps
    cmd = [
        "ffmpeg","-y","-hide_banner","-loglevel","error",
        "-f","lavfi","-i",f"color=c=0x1e3a5f:s={size}:d={duration}:r=25",
        "-f","lavfi","-i",f"sine=frequency=440:duration={duration}",
        "-vf",(
            "drawtext=text='Intro: Welcome to the demo video':fontcolor=white:fontsize=36:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,0,4)',"
            "drawtext=text='Tip 1: Plan your clips around clear moments':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,4,9)',"
            "drawtext=text='Tip 2: Use captions and strong hooks':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,9,15)',"
            "drawtext=text='Tip 3: Finish in CapCut then approve':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,15,20)',"
            "drawtext=text='Outro: Thanks for watching':fontcolor=white:fontsize=36:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,20,24)'"
        ),
        "-shortest","-c:v","libx264","-preset","veryfast","-crf","28","-c:a","aac","-b:a","96k",
        str(path)
    ]
    r = run(cmd, timeout=120)
    if r.returncode != 0:
        # fallback without drawtext (in case ffmpeg build lacks font config)
        cmd2 = ["ffmpeg","-y","-hide_banner","-loglevel","error",
                "-f","lavfi","-i",f"color=c=0x2b6cb0:s={size}:d={duration}:r=25",
                "-f","lavfi","-i",f"sine=frequency=440:duration={duration}",
                "-shortest","-c:v","libx264","-preset","veryfast","-crf","28","-c:a","aac",str(path)]
        r2 = run(cmd2, timeout=120)
        if r2.returncode != 0:
            raise RuntimeError(f"synthetic video failed: {r2.stderr[-500:]}")
    return path

def cut_clip(src: Path, dst: Path, start: float, end: float, aspect: str = "source") -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.1, end - start)
    vf = []
    if aspect == "9:16":
        vf.append("scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black")
    elif aspect == "1:1":
        vf.append("scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2:black")
    elif aspect == "16:9":
        vf.append("scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black")
    cmd = ["ffmpeg","-y","-hide_banner","-loglevel","error","-ss",str(max(0,start)),"-i",str(src),"-t",str(dur)]
    if vf:
        cmd += ["-vf", ",".join(vf), "-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-b:a","128k"]
    else:
        cmd += ["-c","copy","-avoid_negative_ts","make_zero"]
    cmd.append(str(dst))
    r = run(cmd, timeout=300)
    if r.returncode != 0:
        # retry with re-encode if copy failed
        cmd2 = ["ffmpeg","-y","-hide_banner","-loglevel","error","-ss",str(max(0,start)),"-i",str(src),"-t",str(dur)]
        if vf:
            cmd2 += ["-vf",",".join(vf)]
        cmd2 += ["-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-b:a","128k", str(dst)]
        r2 = run(cmd2, timeout=300)
        if r2.returncode != 0:
            raise RuntimeError(f"ffmpeg cut failed: {r2.stderr[-500:]}")
    return dst

def extract_audio(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg","-y","-hide_banner","-loglevel","error","-i",str(src),"-vn","-ac","1","-ar","16000","-c:a","pcm_s16le",str(dst)]
    r = run(cmd, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"audio extract failed: {r.stderr[-500:]}")
    return dst

def make_preview(src: Path, dst: Path) -> Path:
    # lightweight preview mp4
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg","-y","-hide_banner","-loglevel","error","-i",str(src),
           "-vf","scale=640:-2","-c:v","libx264","-preset","veryfast","-crf","28","-c:a","aac","-b:a","96k",str(dst)]
    r = run(cmd, timeout=300)
    if r.returncode != 0:
        # fallback copy
        shutil.copy2(src, dst)
    return dst
