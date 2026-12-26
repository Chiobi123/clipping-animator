"""
Milestone 3 controlled tests (synthetic/controlled fixtures only).
No real videos. No model downloads.
Run: python tests/test_milestone3_multimodal.py
"""
from __future__ import annotations
import json, os, sys, subprocess, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.pipeline.intelligence.select import build_candidates
from app.pipeline.intelligence.ollama_semantic import ollama_available, semantic_hint
from app.pipeline.visual import analyze_visual

passed = failed = 0
def ok(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}  {detail}")

# 1) Genuine Whisper artifact validation (controlled synthetic speech, already run)
p = Path('tests/fixtures/whisper_base_en_result.json')
ok('whisper result artifact exists', p.exists(), str(p))
if p.exists():
    d = json.loads(p.read_text(encoding='utf-8'))
    ok('whisper used base.en cpu int8 local_files_only', d.get('model')=='base.en' and d.get('device')=='cpu' and d.get('compute_type')=='int8' and d.get('local_files_only') is True, d)
    ok('whisper language en', d.get('language')=='en' and d.get('language_probability',0) > 0.9, d.get('language_probability'))
    ok('whisper has segments/words/timestamps', d.get('segment_count',0) >= 5 and d.get('word_count',0) >= 30, (d.get('segment_count'), d.get('word_count')))
    # simple WER-ish sanity: key words present
    text = (d.get('text') or '').lower()
    for kw in ['welcome', 'learn faster', 'practice every day', 'focus on one small skill', 'feedback quickly', 'thank you for watching']:
        ok(f'whisper contains "{kw}"', kw in text, text[:200])
    # timestamps sane
    segs = d.get('segments') or []
    ok('whisper timestamps monotonic', all(segs[i]['end'] <= segs[i+1]['start']+0.5 for i in range(len(segs)-1)), [(s['start'],s['end']) for s in segs])
    ok('whisper word timestamps present', sum(len(s.get('words') or []) for s in segs) >= 30)

# 2) Visual analysis on synthetic generated video (ffmpeg testsrc) - no real video
tmp = Path(tempfile.gettempdir()) / 'avcs_visual_test.mp4'
cmd = ['ffmpeg','-y','-f','lavfi','-i','testsrc=duration=2:size=320x240:rate=15','-pix_fmt','yuv420p',str(tmp)]
r = subprocess.run(cmd, capture_output=True, text=True)
ok('ffmpeg synthetic video created', r.returncode == 0 and tmp.exists(), r.returncode)
if tmp.exists():
    v = analyze_visual(tmp, sample_every_s=0.5, max_samples=10)
    ok('visual available', v.get('available') is True, v)
    m = v.get('measured', {})
    ok('visual has measured signals', all(k in m for k in ['samples','avg_motion','avg_brightness','black_frame_ratio','scene_change_count']), m.keys())
    ok('visual samples > 0', m.get('samples',0) > 0, m)
    ok('visual brightness sane', 0 <= (m.get('avg_brightness') or -1) <= 255, m.get('avg_brightness'))

# 3) Ollama fallback/unavailable
ok('ollama unavailable returns false', ollama_available('http://127.0.0.1:1', 'fake-model')[0] is False)
ok('semantic_hint returns None when unavailable', semantic_hint('http://127.0.0.1:1', 'fake-model', 'This is a long enough text for test.') is None)
# parsing safety: short text
ok('semantic_hint None for short text', semantic_hint('http://127.0.0.1:11434', 'llama3.2:3b', 'hi') is None)

# 4) Multimodal ranking/confidence/coverage
segs = [
    {"start":0,"end":4,"text":"How can you learn faster?"},
    {"start":4,"end":9,"text":"The key is to practice every day with feedback."},
    {"start":9,"end":14,"text":"First focus on one small skill and repeat it."},
    {"start":14,"end":18,"text":"This simple habit can change your results."},
]
visual_mock = {"available": True, "measured": {"avg_motion":8.2,"avg_brightness":120.0,"black_frame_ratio":0.0,"scene_change_count":2}, "heuristic":{"visually_dynamic":True,"is_dark":False,"has_black_frames":False}}
r1 = build_candidates(18, [], segs, 8, 60, 18, preference='educational', is_mock_transcript=False, visual=visual_mock)
ok('multimodal candidate exists', len(r1['candidates']) >= 1)
c = r1['candidates'][0]
ok('multimodal has analysis_coverage', isinstance(c.get('analysis_coverage'), dict), c.get('analysis_coverage'))
ok('coverage transcript real', c['analysis_coverage'].get('transcript') == 'real')
ok('coverage visual measured', c['analysis_coverage'].get('visual') == 'measured')
ok('confidence reflects evidence', c.get('confidence',0) >= 60, c.get('confidence'))
ok('measured signals include visual/qa/repetition', 'visual_available' in c['measured_signals'] and 'qa_pair' in c['measured_signals'] and 'repetition_ratio' in c['measured_signals'])

# 5) mock transcript lowers confidence
r2 = build_candidates(18, [], segs, 8, 60, 18, preference='educational', is_mock_transcript=True, visual=None)
c2 = r2['candidates'][0]
ok('mock transcript lowers confidence', c2['confidence'] < c['confidence'], (c2['confidence'], c['confidence']))
ok('mock coverage labeled', c2['analysis_coverage'].get('transcript') == 'mock')

# 6) repetition/low-value handling
rep = [{"start":0,"end":4,"text":"Practice every day to improve."},{"start":4,"end":8,"text":"Practice every day to improve."},{"start":8,"end":12,"text":"Practice every day to improve."}]
r3 = build_candidates(12, [], rep, 5, 60, 12, preference='educational', is_mock_transcript=True)
ok('repetition handled (excluded or warned)', len(r3['excluded'])>0 or any('Repeated' in w for c in r3['candidates'] for w in c.get('weaknesses',[])), {'cand':len(r3['candidates']),'excl':len(r3['excluded'])})

print(f"\n=== {passed} passed, {failed} failed ===")
sys.exit(1 if failed else 0)
