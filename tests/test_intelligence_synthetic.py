"""
Synthetic fixture tests (no real audio/video processing).
These validate heuristic scoring/ranking/boundary logic only — NOT semantic AI quality.
Run: python tests/test_intelligence_synthetic.py
"""
from __future__ import annotations
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.pipeline.intelligence.select import build_candidates
from app.pipeline.intelligence.scoring import score_candidate

passed = 0
failed = 0

def ok(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}  {detail}")


def segs(items):
    # items: (start,end,text)
    return [{"start": s, "end": e, "text": t} for s,e,t in items]

# 1. Strong educational explanation
edu = segs([
    (0,4,"Have you ever wondered why most videos fail to get views?"),
    (4,9,"The key reason is that they start too slowly and never give a clear hook."),
    (9,14,"Here is a simple tip: start with a question, then give the answer fast."),
    (14,18,"For example, show the result first and then explain the steps."),
    (18,22,"That is the most important lesson for better retention."),
])
r = build_candidates(22, [], edu, 10, 60, 20, preference="educational", is_mock_transcript=True)
ok("edu generates candidates", len(r["candidates"]) >= 1, r)
top = r["candidates"][0]
ok("edu has explanation", len(top["explanation"]) > 10)
ok("edu has dimension scores", len(top["dimension_scores"]) == 9, top["dimension_scores"].keys())
ok("edu overall score in range", 0 <= top["overall_score"] <= 100, top["overall_score"])
ok("edu mock labelled", top["is_mock_transcript"] is True)
ok("edu has confidence", isinstance(top["confidence"], (int,float)))

# 2. Question followed by useful answer
qa = segs([
    (0,3,"What is the fastest way to learn a new skill?"),
    (3,8,"The answer is deliberate practice with immediate feedback."),
    (8,13,"You should focus on one small skill and repeat it every day."),
    (13,16,"That simple habit makes a big difference."),
])
r = build_candidates(16, [], qa, 8, 60, 15, preference="educational", is_mock_transcript=True)
ok("qa candidate exists", len(r["candidates"]) >= 1)
ok("qa hook detected", r["candidates"][0]["hook_type"] in ("question","advice","insight","strong_claim"))

# 3. Story with beginning and conclusion
story = segs([
    (0,4,"When I started my first business, I had no idea what I was doing."),
    (4,9,"Then one day everything went wrong and I almost gave up."),
    (9,14,"But I learned an important lesson about listening to customers."),
    (14,18,"Finally, the business grew and I was proud of the result."),
])
r = build_candidates(18, [], story, 8, 60, 18, preference="storytelling", is_mock_transcript=True)
ok("story candidate exists", len(r["candidates"]) >= 1)
ok("story storytelling score present", "storytelling" in r["candidates"][0]["dimension_scores"])

# 4. Surprising statement
surprise = segs([
    (0,4,"Nobody tells you this secret about productivity."),
    (4,9,"Actually, working fewer hours can make you more effective."),
    (9,13,"The reason is that your brain needs rest to solve hard problems."),
])
r = build_candidates(13, [], surprise, 5, 60, 13, preference="entertainment", is_mock_transcript=True)
ok("surprise hook detected", r["candidates"][0]["hook_type"] in ("surprising","strong_claim","question","insight","advice"))

# 5. Long pause followed by speech
pausey = segs([
    (0,2,"Welcome back."),
    (8,12,"Here is the important point after that long pause."),
    (12,16,"You need to stay focused on the main idea."),
])
r = build_candidates(16, [], pausey, 5, 60, 16, preference="general", is_mock_transcript=True)
ok("pause case returns result", len(r["candidates"]) >= 1)
# measured signals should show coverage/silence info
ms = r["candidates"][0]["measured_signals"]
ok("pause measured signals present", "leading_silence_s" in ms and "transcript_coverage" in ms)

# 6. Incomplete sentence ending
incomplete = segs([
    (0,4,"The most important thing you should remember is"),
    (4,8,"because when you do this"),
])
r = build_candidates(8, [], incomplete, 5, 60, 8, preference="general", is_mock_transcript=True)
# may be excluded or warned
all_items = r["candidates"] + [{"weaknesses": []}]
has_warning = any("abrupt" in w.lower() or "incomplete" in w.lower() or "mid" in w.lower() for c in r["candidates"] for w in c.get("weaknesses",[]))
ok("incomplete gets warning or exclusion", has_warning or len(r["excluded"]) > 0, f"weaknesses={[c.get('weaknesses') for c in r['candidates']]} excluded={r['excluded']}")

# 7. Several overlapping candidate moments
overlap = segs([
    (0,5,"This is a great tip for beginners."),
    (3,8,"This is a great tip for beginners and it really works."),
    (6,11,"This is a great tip for beginners and it really works well."),
    (11,16,"Now here is another useful idea about practice."),
])
r = build_candidates(16, [], overlap, 5, 60, 10, preference="general", is_mock_transcript=True)
ok("overlap deduped", len(r["candidates"]) <= 2, len(r["candidates"]))
ok("overlap recorded exclusions", any(e["reason"] in ("overlap_duplicate","duplicate_text","too_short","low_quality") for e in r["excluded"]) or len(r["candidates"])<4, r["excluded"])

# 8. Repeated statements
repeat = segs([
    (0,5,"Practice every day to improve your skills."),
    (5,10,"Practice every day to improve your skills."),
    (10,15,"Practice every day to improve your skills."),
])
r = build_candidates(15, [], repeat, 5, 60, 10, preference="educational", is_mock_transcript=True)
ok("repeats deduped/excluded", len(r["candidates"]) <= 2, f"cands={len(r['candidates'])} excl={len(r['excluded'])}")

# 9. Weak opening with strong ending
weak_start = segs([
    (0,4,"Um so yeah okay."),
    (4,8,"Anyway let us start."),
    (8,13,"Here is the key lesson: focus on one thing and finish it."),
    (13,18,"That single habit can completely change your results."),
])
r = build_candidates(18, [], weak_start, 5, 60, 18, preference="motivational", is_mock_transcript=True)
ok("weak-start case returns candidate", len(r["candidates"]) >= 1)

# 10. Clip that requires additional context (starts mid-sentence)
mid = segs([
    (0,4,"and then he said that was the reason it failed."),
    (4,8,"which is why nobody should do that again."),
])
r = build_candidates(8, [], mid, 4, 60, 8, preference="general", is_mock_transcript=True)
has_ctx_warning = any("context" in w.lower() or "mid-sentence" in w.lower() or "abrupt" in w.lower() for c in r["candidates"] for w in c.get("weaknesses",[]))
ok("mid-sentence/context warning", has_ctx_warning or len(r["excluded"])>0, [c.get("weaknesses") for c in r["candidates"]])

# 11. Preference affects weights
base = build_candidates(16, [], qa, 8, 60, 15, preference="general", is_mock_transcript=True)
biz = build_candidates(16, [], qa, 8, 60, 15, preference="business", is_mock_transcript=True)
ok("preference stored", base["candidates"][0]["preference"] == "general")
ok("business preference stored", biz["candidates"][0]["preference"] == "business")
ok("weights differ by preference", base["candidates"][0]["weights"] != biz["candidates"][0]["weights"])

# 12. No transcript fallback
r = build_candidates(30, [], [], 10, 60, 20, preference="general", is_mock_transcript=True)
ok("no-transcript fallback works", len(r["candidates"]) >= 1)

print(f"\n=== {passed} passed, {failed} failed ===")
sys.exit(1 if failed else 0)
