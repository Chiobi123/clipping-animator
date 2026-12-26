"""
Regression tests for validated blockers: duration accuracy and gap penalty.
Run: python tests/test_p1_p2_fixes.py
"""
from __future__ import annotations
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.pipeline.ffmpeg import make_synthetic_video, cut_clip, ffprobe_info
from app.pipeline.intelligence.select import build_candidates

passed = failed = 0
def ok(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print("PASS ", name)
    else:
        failed += 1
        print("FAIL ", name, detail)

# 1) accurate cut duration (re-encode)
with tempfile.TemporaryDirectory() as td:
    td=Path(td)
    src = td/'src.mp4'
    make_synthetic_video(src, duration=12)
    out = td/'clip.mp4'
    cut_clip(src, out, 2.0, 7.5, aspect='source')
    info = ffprobe_info(out)
    dur = float(info.get('duration_s') or 0)
    ok('cut duration close to requested', abs(dur - 5.5) < 0.5, dur)
    ok('cut has video stream', bool(info.get('vcodec')), info.get('vcodec'))
    ok('cut has audio stream', bool(info.get('acodec')), info.get('acodec'))

# 2) gap penalty reduces score / adds warning
segments = [
    {"start": 0.0, "end": 3.0, "text": "Hello this is an introduction to the topic."},
    {"start": 20.0, "end": 23.0, "text": "Now a completely different thing happens later."},
]
r = build_candidates(30, [], segments, 10, 60, 30, preference='general', is_mock_transcript=False)
c = r['candidates'][0] if r['candidates'] else None
ok('gap candidate returned', c is not None)
if c:
    ws = ' '.join(c.get('weaknesses') or []).lower()
    ok('gap warning present', ('gap' in ws or 'coverage' in ws), c.get('weaknesses'))
    ok('confidence capped', float(c.get('confidence') or 0) <= 85, c.get('confidence'))

# 3) unreliable transcript still marked but not dropped as sole reason
r2 = build_candidates(30, [], [], 10, 60, 20, preference='general', is_mock_transcript=True)
ok('mock fallback still returns candidate', len(r2['candidates']) >= 1)

print(f"\n=== {passed} passed, {failed} failed ===")
sys.exit(1 if failed else 0)
