"""
Milestone 4 synthetic tests (no real videos, no model downloads).
Run: python tests/test_milestone4_editing.py
"""
from __future__ import annotations
import json, os, sys, subprocess, tempfile, shutil
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.pipeline.subtitles import build_cues, write_srt, write_ass, PRESETS, recommend_preset
from app.pipeline.editing import recommend_crop, analyze_audio, build_editing_recommendations
from app.pipeline.handoff import make_handoff_package
from app.pipeline.qa import analyze_export
from app.pipeline.ffmpeg import make_synthetic_video

passed = failed = 0
def ok(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}  {detail}")

# 1) Subtitle grouping/timing
segments = [
    {"start":0.0,"end":2.0,"text":"Hello and welcome to this lesson.","words":[
        {"start":0.0,"end":0.3,"word":"Hello"},{"start":0.3,"end":0.5,"word":"and"},{"start":0.5,"end":0.9,"word":"welcome"},
        {"start":0.9,"end":1.0,"word":"to"},{"start":1.0,"end":1.2,"word":"this"},{"start":1.2,"end":2.0,"word":"lesson."}]},
    {"start":2.2,"end":5.0,"text":"Today we learn one simple editing tip.","words":[
        {"start":2.2,"end":2.5,"word":"Today"},{"start":2.5,"end":2.7,"word":"we"},{"start":2.7,"end":3.0,"word":"learn"},
        {"start":3.0,"end":3.2,"word":"one"},{"start":3.2,"end":3.6,"word":"simple"},{"start":3.6,"end":4.1,"word":"editing"},{"start":4.1,"end":5.0,"word":"tip."}]},
]
cues = build_cues(segments, max_words=5, max_lines=2, max_chars=42)
ok('cues generated', len(cues) >= 2, len(cues))
ok('cue timing sane', all(c['end'] > c['start'] for c in cues), cues)
ok('cue text punctuated/capitalized', all(c['text'][0].isupper() for c in cues if c['text']), [c['text'] for c in cues])

# 2) SRT + ASS generation
tmp = Path(tempfile.gettempdir()) / 'm4_subs'
tmp.mkdir(exist_ok=True)
srt = write_srt(cues, tmp/'test.srt')
ass = write_ass(cues, tmp/'test.ass', preset_key='clean', title='Test')
ok('srt exists', srt.exists())
ok('ass exists', ass.exists())
srt_txt = srt.read_text(encoding='utf-8')
ass_txt = ass.read_text(encoding='utf-8')
ok('srt has timestamps', '-->' in srt_txt)
ok('ass has styles/events', '[V4+ Styles]' in ass_txt and 'Dialogue:' in ass_txt)

# 3) presets
ok('presets present', all(k in PRESETS for k in ['clean','podcast','educational','bold_social','minimal','cinematic']))
ok('preset recommendation', recommend_preset('podcast') == 'podcast' and recommend_preset('business') == 'clean')

# 4) crop recommendation logic (heuristic)
crop = recommend_crop({'width':1920,'height':1080}, {'available':True,'measured':{'avg_motion':2.0,'black_frame_ratio':0.0,'orientation':'landscape'},'heuristic':{}})
ok('crop heuristic landscape', crop['source_orientation']=='landscape' and crop['recommended_9x16']=='center_crop')
crop2 = recommend_crop({'width':1080,'height':1920}, {'available':True,'measured':{'avg_motion':1.0,'black_frame_ratio':0.0,'orientation':'portrait'},'heuristic':{}})
ok('crop portrait', 'minimal' in crop2['recommended_9x16'] or crop2['source_orientation']=='portrait')
ok('crop has manual note', 'CapCut' in crop['manual_adjustment'])

# 5) audio analysis on synthetic video
vid = Path(tempfile.gettempdir()) / 'm4_audio.mp4'
if vid.exists(): vid.unlink()
make_synthetic_video(vid, duration=4, size='320x240')
ok('synthetic video for audio exists', vid.exists())
audio = analyze_audio(vid)
ok('audio analysis returns structure', 'measured' in audio and 'heuristics' in audio)
ok('audio measured has keys', 'mean_volume_db' in audio['measured'])

# 6) editing recommendations
clip = {'idx':1,'start_s':0,'end_s':12,'duration_s':12,'text':'How to learn faster. Practice every day.','reason':'hook','explanation':'test','title':'t','description':'d','hashtags':[]}
recs = build_editing_recommendations(clip=clip, segments=segments, visual={'available':True,'measured':{'scene_change_count':2,'avg_motion':5.0}}, audio=audio, preference='educational')
ok('recs have profile', recs['profile']=='educational')
ok('recs have items', len(recs['recommendations']) >= 5)
ok('recs have required fields', all(k in recs['recommendations'][0] for k in ['timestamp','recommendation','reason','confidence','mode']))

# 7) handoff package completeness
clip_dir = Path(tempfile.gettempdir()) / 'm4_handoff_clip'
if clip_dir.exists(): shutil.rmtree(clip_dir)
clip_dir.mkdir(parents=True)
# create source/preview
shutil.copy2(vid, clip_dir/'clip_source.mp4')
shutil.copy2(vid, clip_dir/'preview.mp4')
video = {'id':1,'filename':'demo.mp4','width':320,'height':240}
clip_meta = {**clip, 'preview_path': str(clip_dir/'preview.mp4')}
pkg = make_handoff_package(clip_dir, clip_meta, video, segments, visual={'available':True,'measured':{'avg_motion':2.0,'black_frame_ratio':0.0,'orientation':'landscape'},'heuristic':{}}, preference='educational')
ok('handoff dir exists', pkg.exists())
expected = {'clip_source.mp4','preview.mp4','subtitles.srt','subtitles.ass','metadata.json','edit_instructions.md','editing_recommendations.json','crop_recommendations.json','audio_analysis.json','thumbnail.jpg'}
ok('handoff has required files', expected.issubset(set(p.name for p in pkg.iterdir())), set(p.name for p in pkg.iterdir()))
meta = json.loads((pkg/'metadata.json').read_text(encoding='utf-8'))
ok('metadata has subtitle preset', meta.get('subtitle',{}).get('preset')=='educational')

# 8) export QA
report = analyze_export(clip_dir/'clip_source.mp4', expected={'duration_s':4,'aspect':'16:9'})
ok('qa report has checks', len(report.get('checks',[])) >= 4)
ok('qa measured duration', report.get('measured',{}).get('duration_s') is not None)
ok('qa summary present', report.get('summary') in ('PASS','PASS WITH WARNINGS','FAIL'))

# 9) failure handling
bad = analyze_export(Path('Z:/nope/missing.mp4'))
ok('qa handles missing file', bad['ok'] is False and len(bad['errors'])>0)

print(f"\n=== {passed} passed, {failed} failed ===")
sys.exit(1 if failed else 0)
