from __future__ import annotations
import re

HOOK_PATTERNS = {
    "question": [r"\?", r"\b(what|why|how|when|where|who|can you|do you|did you|have you)\b"],
    "surprising": [r"\b(surpris|shock|unexpected|nobody|never|actually|truth|secret|myth)\b"],
    "strong_claim": [r"\b(best|worst|always|never|biggest|most important|the reason|you need to|must)\b"],
    "advice": [r"\b(tip|advice|should|try|step|here's how|how to|do this|don't)\b"],
    "story": [r"\b(when i|one day|i remember|story|started|then|suddenly|finally)\b"],
    "list": [r"\b(first|second|third|number one|step one|three ways|five tips)\b"],
    "insight": [r"\b(lesson|learned|means|because|the point|key|important|insight)\b"],
}

EMOTION_PATTERNS = {
    "excitement": [r"\b(amazing|incredible|awesome|love|wow|excited)\b"],
    "humor": [r"\b(funny|hilarious|joke|laugh)\b"],
    "tension": [r"\b(problem|risk|danger|hard|struggle|mistake|fail)\b"],
    "inspiration": [r"\b(hope|believe|possible|grow|success|proud)\b"],
}

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())

def detect_hooks(text: str) -> list[str]:
    t = _norm(text)
    found = []
    for name, pats in HOOK_PATTERNS.items():
        if any(re.search(p, t) for p in pats):
            found.append(name)
    return found

def detect_emotions(text: str) -> list[str]:
    t = _norm(text)
    found = []
    for name, pats in EMOTION_PATTERNS.items():
        if any(re.search(p, t) for p in pats):
            found.append(name)
    return found

def sentence_complete(text: str) -> bool:
    t = (text or "").strip()
    if not t: return False
    return bool(re.search(r'[.!?]["\']?$' , t))

def starts_mid_sentence(text: str) -> bool:
    t = (text or "").strip()
    if not t: return False
    # heuristic: starts lowercase and not a common starter
    return bool(re.match(r'^[a-z]', t)) and not re.match(r'^(i|i\'m|we|you|he|she|they|it)\b', t.lower())

def ends_incomplete(text: str) -> bool:
    t = (text or "").strip()
    if not t: return True
    if re.search(r'\b(and|or|but|because|so|to|the|a|of|if|when|that|which|with|for)\s*$', t.lower()):
        return True
    return not sentence_complete(t)

def transcript_for_window(segments: list[dict], start_s: float, end_s: float) -> tuple[str, list[dict]]:
    selected = []
    for seg in segments:
        s=float(seg.get('start',0)); e=float(seg.get('end',0))
        if e < start_s or s > end_s: continue
        selected.append(seg)
    text = " ".join((s.get('text') or '').strip() for s in selected).strip()
    return text, selected

def speech_quality_signals(segments: list[dict], start_s: float, end_s: float) -> dict:
    text, sel = transcript_for_window(segments, start_s, end_s)
    words = [w for w in re.split(r'\s+', text) if w]
    duration = max(0.1, end_s - start_s)
    wps = len(words) / duration
    pauses = 0
    prev_end = None
    for seg in sel:
        s = float(seg.get('start', 0)); e = float(seg.get('end', 0))
        if prev_end is not None and s - prev_end > 1.2:
            pauses += 1
        prev_end = e
    return {
        "text": text,
        "segment_count": len(sel),
        "word_count": len(words),
        "words_per_second": round(wps, 3),
        "long_pauses": pauses,
        "has_speech": len(words) >= 5,
    }


def detect_repetition(text: str) -> dict:
    """Heuristic repetition detection (lexical, not semantic)."""
    words = [w.lower() for w in re.findall(r"[a-zA-Z']+", text or "") if len(w) > 3]
    if len(words) < 8:
        return {"repeated": False, "repeat_ratio": 0.0, "top_repeat": None}
    uniq = len(set(words))
    ratio = 1.0 - (uniq / max(1, len(words)))
    # repeated bigrams
    bigrams = [" ".join(words[i:i+2]) for i in range(len(words)-1)]
    top = None
    top_count = 0
    if bigrams:
        from collections import Counter
        c = Counter(bigrams)
        top, top_count = c.most_common(1)[0]
    repeated = ratio > 0.55 or top_count >= 3
    return {"repeated": repeated, "repeat_ratio": round(ratio, 3), "top_repeat": top if top_count >= 3 else None}


def detect_qa_structure(segments: list[dict], start_s: float, end_s: float) -> dict:
    """Heuristic Q&A pairing: question segment followed by a longer answer segment."""
    _, sel = transcript_for_window(segments, start_s, end_s)
    has_question = False
    has_answer = False
    for i, seg in enumerate(sel):
        t = (seg.get('text') or '').strip()
        if '?' in t or re.search(r'^\s*(what|why|how|when|where|who|do|does|did|can|could|would|is|are)\b', t.lower()):
            has_question = True
            # answer heuristic: next segment exists and is not a short question
            if i + 1 < len(sel):
                nxt = (sel[i+1].get('text') or '').strip()
                if len(nxt.split()) >= 5 and '?' not in nxt[-3:]:
                    has_answer = True
    return {"has_question": has_question, "has_answer_after_question": has_answer, "qa_pair": has_question and has_answer}


def detect_topic_shift(segments: list[dict], start_s: float, end_s: float) -> dict:
    """Heuristic topic shift: low lexical overlap between first and second half."""
    _, sel = transcript_for_window(segments, start_s, end_s)
    if len(sel) < 4:
        return {"topic_shift": False, "overlap": None}
    mid = len(sel) // 2
    a = set(re.findall(r"[a-zA-Z']{4,}", " ".join(s.get('text','') for s in sel[:mid]).lower()))
    b = set(re.findall(r"[a-zA-Z']{4,}", " ".join(s.get('text','') for s in sel[mid:]).lower()))
    if not a or not b:
        return {"topic_shift": False, "overlap": None}
    overlap = len(a & b) / max(1, len(a | b))
    return {"topic_shift": overlap < 0.08, "overlap": round(overlap, 3)}

def silence_risk(segments: list[dict], start_s: float, end_s: float) -> dict:
    text, sel = transcript_for_window(segments, start_s, end_s)
    if not sel:
        return {"leading_silence": end_s-start_s, "trailing_silence": end_s-start_s, "coverage": 0.0}
    first = float(sel[0].get('start', start_s)); last = float(sel[-1].get('end', end_s))
    covered = sum(max(0.0, min(end_s,float(s.get('end',0))) - max(start_s,float(s.get('start',0)))) for s in sel)
    return {
        "leading_silence": round(max(0.0, first-start_s),3),
        "trailing_silence": round(max(0.0, end_s-last),3),
        "coverage": round(min(1.0, covered / max(0.1,end_s-start_s)),3),
    }
