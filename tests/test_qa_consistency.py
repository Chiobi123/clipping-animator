import os, subprocess, tempfile
from pathlib import Path

def make_video(path, w=640, h=360, dur=2):
    subprocess.run(['ffmpeg','-y','-f','lavfi','-i',f'color=c=black:s={w}x{h}:d={dur}','-f','lavfi','-i','anullsrc=r=44100:cl=mono','-t',str(dur),'-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(path)], capture_output=True, text=True)

def test():
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
    from app.pipeline.qa import analyze_export
    passed=failed=0
    def ok(name,cond,detail=""):
        nonlocal passed,failed
        if cond: passed+=1; print('PASS |',name)
        else: failed+=1; print('FAIL |',name,'|',detail)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'v.mp4'
        make_video(p, 640, 360, 2)
        # aspect mismatch is blocking when expected
        r=analyze_export(p, expected={'duration_s':2,'aspect':'9:16'})
        ok('aspect mismatch => ok false', r['ok'] is False, r.get('summary'))
        ok('aspect mismatch => summary FAIL', r.get('summary')=='FAIL', r.get('summary'))
        ok('aspect mismatch => blocking_failures includes aspect_ratio', 'aspect_ratio' in (r.get('blocking_failures') or []), r.get('blocking_failures'))
        aspect = [c for c in r['checks'] if c['name']=='aspect_ratio'][0]
        ok('aspect check marked blocking', aspect.get('severity')=='blocking' and aspect['pass'] is False, aspect)
        # matching aspect passes
        r2=analyze_export(p, expected={'duration_s':2,'aspect':'16:9'})
        ok('matching aspect => ok true', r2['ok'] is True, r2.get('summary'))
        ok('matching aspect => no blocking failures', len(r2.get('blocking_failures') or [])==0, r2.get('blocking_failures'))
        # no expected aspect: aspect is warning-level unknown only if no ratio? ratio exists so pass
        r3=analyze_export(p, expected={'duration_s':2})
        ok('no expected aspect => ok true', r3['ok'] is True, r3.get('summary'))
        # missing file
        r4=analyze_export(Path(td)/'missing.mp4', expected={'duration_s':2})
        ok('missing file fails', r4['ok'] is False and r4.get('summary')=='FAIL', r4.get('summary'))
    print(f'=== {passed} passed, {failed} failed ===')
    return 1 if failed else 0

if __name__=='__main__':
    raise SystemExit(test())
