from __future__ import annotations
from difflib import SequenceMatcher
from .scoring import score_candidate
from .signals import transcript_for_window, starts_mid_sentence, ends_incomplete, sentence_complete


def _overlap_ratio(a_start, a_end, b_start, b_end) -> float:
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    union = max(0.001, max(a_end, b_end) - min(a_start, b_start))
    return inter / union


def _text_sim(a: str, b: str) -> float:
    a = (a or "").strip().lower(); b = (b or "").strip().lower()
    if not a or not b: return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _gap_penalty(start_s: float, end_s: float, segments: list[dict]) -> tuple[float, list[str]]:
    """Penalize windows that span large no-transcript gaps (scene/silence discontinuities)."""
    if not segments: return 0.0, []
    segs = sorted(segments, key=lambda s: float(s.get('start', 0)))
    inside = [s for s in segs if float(s.get('end',0)) >= start_s and float(s.get('start',0)) <= end_s]
    if len(inside) < 2: return 0.0, []
    penalty = 0.0; warnings=[]
    for a,b in zip(inside, inside[1:]):
        gap = float(b.get('start',0)) - float(a.get('end',0))
        if gap >= 8:
            penalty += min(18.0, gap / 2.0)
            warnings.append(f"Large internal silence/gap ({gap:.1f}s)")
        # lexical jump heuristic: very low overlap between adjacent segments across a gap
    # also if transcript coverage inside window is poor
    covered = sum(max(0.0, min(end_s,float(s.get('end',0))) - max(start_s,float(s.get('start',0)))) for s in inside)
    dur = max(0.1, end_s-start_s)
    if covered/dur < 0.45:
        penalty += 10.0
        warnings.append("Low speech coverage inside clip window")
    return min(30.0, penalty), warnings[:3]


def _snap_to_segments(start_s: float, end_s: float, segments: list[dict], duration_s: float, pad_before=0.15, pad_after=0.25) -> tuple[float, float, str]:
    selected = [s for s in segments if not (float(s.get('end', 0)) < start_s or float(s.get('start', 0)) > end_s)]
    if not selected:
        return max(0.0, start_s), min(duration_s, end_s), ""
    st = max(0.0, float(selected[0].get('start', start_s)) - pad_before)
    en = min(duration_s, float(selected[-1].get('end', end_s)) + pad_after)
    text = " ".join((s.get('text') or '').strip() for s in selected).strip()
    if ends_incomplete(text):
        last_end = float(selected[-1].get('end', end_s))
        for s in segments:
            ss = float(s.get('start', 0))
            if ss >= last_end and (ss - last_end) <= 1.5 and (en - st) < 90:
                en = min(duration_s, float(s.get('end', en)) + pad_after)
                selected.append(s)
                text = " ".join((x.get('text') or '').strip() for x in selected).strip()
                if sentence_complete(text):
                    break
    if starts_mid_sentence(text) and len(selected) > 1:
        alt = selected[1:]
        alt_text = " ".join((s.get('text') or '').strip() for s in alt).strip()
        if not starts_mid_sentence(alt_text):
            selected = alt
            st = max(0.0, float(selected[0].get('start', st)) - pad_before)
            text = alt_text
    return round(st, 3), round(max(st + 0.5, en), 3), text


def _generate_windows(duration_s: float, scenes: list[dict], segments: list[dict], min_s: int, max_s: int, target_s: int) -> list[dict]:
    windows = []
    if segments:
        cur = []
        cur_start = None
        cur_end = None
        for seg in segments:
            s = float(seg.get('start', 0)); e = float(seg.get('end', s))
            if cur_start is None:
                cur_start, cur_end, cur = s, e, [seg]
                continue
            prospective = e - cur_start
            text_so_far = " ".join((x.get('text') or '') for x in cur)
            boundary = sentence_complete(text_so_far) and prospective >= min_s
            if (prospective >= target_s and boundary) or prospective >= max_s:
                windows.append({"start_s": cur_start, "end_s": cur_end, "segments": list(cur)})
                cur_start, cur_end, cur = s, e, [seg]
            else:
                cur.append(seg); cur_end = e
        if cur_start is not None:
            windows.append({"start_s": cur_start, "end_s": cur_end, "segments": list(cur)})
    if not windows and scenes:
        for sc in scenes:
            st, en = float(sc['start']), float(sc['end'])
            if en - st >= 2:
                windows.append({"start_s": st, "end_s": en, "segments": []})
    if not windows:
        t = 0.0
        while t < duration_s:
            e = min(duration_s, t + target_s)
            windows.append({"start_s": t, "end_s": e, "segments": []})
            if e >= duration_s:
                break
            t = e
    return windows


def build_candidates(duration_s: float, scenes: list[dict], segments: list[dict], min_s: int, max_s: int, target_s: int,
                     preference: str = "general", is_mock_transcript: bool = False, semantic_hints: dict | None = None, visual: dict | None = None,
                     transcript_reliability: dict | None = None) -> dict:
    raw_windows = _generate_windows(duration_s, scenes, segments, min_s, max_s, target_s)
    candidates = []
    excluded = []
    seen_texts = []
    transcript_reliability = transcript_reliability or {}
    transcript_unreliable = bool(is_mock_transcript) or not bool(transcript_reliability.get("is_reliable", True))

    for w in raw_windows:
        st, en, text = _snap_to_segments(float(w['start_s']), float(w['end_s']), segments, duration_s)
        dur = round(en - st, 3)
        if dur < max(5, min_s * 0.6):
            excluded.append({"start_s": st, "end_s": en, "reason": "too_short", "detail": f"Duration {dur:.1f}s below minimum"})
            continue
        if dur > max_s * 1.5:
            cur = st
            while cur < en:
                part_end = min(en, cur + target_s)
                part_text, _ = transcript_for_window(segments, cur, part_end)
                candidates.append({"start_s": round(cur, 3), "end_s": round(part_end, 3), "duration_s": round(part_end - cur, 3), "text": part_text})
                cur = part_end
            continue
        if not text:
            text, _ = transcript_for_window(segments, st, en)
        candidates.append({"start_s": st, "end_s": en, "duration_s": dur, "text": text})

    scored = []
    for c in candidates:
        text = c.get("text", "")
        s = score_candidate(text=text, start_s=c['start_s'], end_s=c['end_s'], duration_s=c['duration_s'],
                            video_duration_s=duration_s, segments=segments, scenes=scenes, preference=preference,
                            semantic=(semantic_hints or {}).get(str(c['start_s'])), is_mock_transcript=is_mock_transcript, visual=visual)
        item = {**c, **s, "preference": preference}
        reasons = []
        if len(segments) > 0:
            if s['measured_signals']['word_count'] < 4:
                reasons.append("very_low_speech")
            if s['dimension_scores']['context_completeness'] < 30:
                reasons.append("low_context_completeness")
            if s['dimension_scores']['standalone_value'] < 25:
                reasons.append("low_standalone_value")
            if s['measured_signals']['transcript_coverage'] < 0.15:
                reasons.append("mostly_silence")
        # penalize scene/speech discontinuity (Job 9 issue)
        gap_pen, gap_warnings = _gap_penalty(c['start_s'], c['end_s'], segments)
        if gap_pen > 0:
            item['overall_score'] = round(max(0.0, float(item.get('overall_score') or 0) - gap_pen), 2)
            item['score'] = item['overall_score']
            item['weaknesses'] = list(item.get('weaknesses') or []) + gap_warnings
            item['confidence'] = min(float(item.get('confidence') or 0), 75.0)
        # honesty: confidence is evidence completeness, not clip quality
        item['confidence'] = min(float(item.get('confidence') or 0), 85.0)
        if item.get('hook_type') == 'question' and not (item.get('hooks_detected') or []):
            item['hook_type'] = 'statement'
        if transcript_unreliable:
            item['confidence'] = min(float(item.get('confidence') or 0), 35.0)
            item['overall_score'] = round(min(float(item.get('overall_score') or 0), 45.0), 2)
            item['score'] = item['overall_score']
            warn = "Transcript unreliable/mock; clip scoring and subtitles may be inaccurate."
            item['weaknesses'] = list(item.get('weaknesses') or []) + [warn]
            item['explanation'] = (item.get('explanation') or '') + " WARNING: transcript unreliable; treat as visual/scene-based draft only."
            item.setdefault('quality_flags', [])
            item['quality_flags'].append("unreliable_transcript")
        item['quality_flags'] = reasons + ([f for f in item.get('quality_flags', []) if f not in reasons])
        dup = False
        for prev in seen_texts:
            if _text_sim(text, prev['text']) > 0.90:
                excluded.append({"start_s": c['start_s'], "end_s": c['end_s'], "reason": "duplicate_text", "detail": f"Very similar to candidate at {prev['start_s']:.1f}s"})
                dup = True
                break
        if dup:
            continue
        seen_texts.append({"start_s": c['start_s'], "text": text})
        # exclude only for content-quality reasons (not merely unreliable transcript)
        hard_reasons = [r for r in reasons if r != "unreliable_transcript"]
        if hard_reasons and float(item.get('overall_score') or 0) < 35:
            excluded.append({"start_s": c['start_s'], "end_s": c['end_s'], "reason": "low_quality", "detail": ", ".join(hard_reasons)})
            continue
        scored.append(item)

    scored.sort(key=lambda x: x['overall_score'], reverse=True)
    kept = []
    for c in scored:
        overlap = None
        for k in kept:
            o = _overlap_ratio(c['start_s'], c['end_s'], k['start_s'], k['end_s'])
            if o > 0.72:
                overlap = (k, o)
                break
        if overlap:
            k, o = overlap
            excluded.append({"start_s": c['start_s'], "end_s": c['end_s'], "reason": "overlap_duplicate", "detail": f"Overlaps {o:.0%} with stronger candidate {k['start_s']:.1f}s-{k['end_s']:.1f}s"})
            continue
        kept.append(c)

    kept.sort(key=lambda x: (-x['overall_score'], x['start_s']))
    final = kept[:8]
    out = []
    for i, c in enumerate(final, 1):
        out.append({
            "idx": i,
            "start_s": round(float(c['start_s']), 3),
            "end_s": round(float(c['end_s']), 3),
            "duration_s": round(float(c['duration_s']), 3),
            "score": c['overall_score'],
            "overall_score": c['overall_score'],
            "dimension_scores": c['dimension_scores'],
            "weights": c['weights'],
            "hook_type": c['hook_type'],
            "hooks_detected": c['hooks_detected'],
            "emotions_detected": c['emotions_detected'],
            "measured_signals": c['measured_signals'],
            "analysis_coverage": c.get('analysis_coverage', {}),
            "confidence": c['confidence'],
            "confidence_note": c['confidence_note'],
            "weaknesses": c['weaknesses'],
            "quality_flags": c.get('quality_flags', []),
            "explanation": c['explanation'],
            "reason": c['explanation'][:220],
            "transcript_excerpt": (c.get('text') or '')[:400],
            "text": (c.get('text') or '')[:1000],
            "semantic_used": c.get('semantic_used', False),
            "is_mock_transcript": c.get('is_mock_transcript', False),
            "preference": preference,
        })
    return {"candidates": out, "excluded": excluded[:50], "preference": preference, "is_mock_transcript": is_mock_transcript, "transcript_unreliable": transcript_unreliable, "transcript_reliability": transcript_reliability}
