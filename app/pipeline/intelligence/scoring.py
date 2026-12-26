from __future__ import annotations
from .signals import (detect_hooks, detect_emotions, starts_mid_sentence, ends_incomplete, sentence_complete,
                       speech_quality_signals, silence_risk, detect_repetition, detect_qa_structure, detect_topic_shift)
from .config import weights_for

def _clamp(v: float, lo=0.0, hi=100.0) -> float:
    return max(lo, min(hi, v))

def score_candidate(*, text: str, start_s: float, end_s: float, duration_s: float, video_duration_s: float,
                    segments: list[dict], scenes: list[dict], preference: str = "general",
                    semantic: dict | None = None, is_mock_transcript: bool = False, visual: dict | None = None) -> dict:
    weights = weights_for(preference)
    hooks = detect_hooks(text)
    emotions = detect_emotions(text)
    sq = speech_quality_signals(segments, start_s, end_s)
    sil = silence_risk(segments, start_s, end_s)
    words = sq["word_count"]
    dur = max(0.1, end_s - start_s)
    rep = detect_repetition(text)
    qa = detect_qa_structure(segments, start_s, end_s)
    topic = detect_topic_shift(segments, start_s, end_s)

    # 1 Hook strength (heuristic from transcript cues)
    hook = 35.0
    if hooks: hook += min(40, 12 * len(hooks))
    if start_s < 30: hook += 8
    if "?" in text: hook += 10
    if words < 8: hook -= 15
    hook = _clamp(hook)

    # 2 Information value
    info = 30.0
    info_cues = sum(1 for k in ["how","why","step","tip","learn","because","example","key","important","show"] if k in text.lower())
    info += min(45, info_cues * 7)
    if words > 25: info += 10
    if words < 10: info -= 15
    info = _clamp(info)

    # 3 Emotional value (heuristic/inferred from text cues only)
    emo = 25.0
    if emotions: emo += min(45, 12 * len(emotions))
    if "!" in text: emo += 5
    if not emotions: emo -= 5
    emo = _clamp(emo)

    # 4 Storytelling
    story = 30.0
    story_cues = sum(1 for k in ["when","then","because","so","finally","started","ended","but","after"] if k in text.lower())
    story += min(35, story_cues * 6)
    if hooks and "story" in hooks: story += 20
    if sentence_complete(text) and not starts_mid_sentence(text): story += 10
    if words < 15: story -= 10
    story = _clamp(story)

    # 5 Context completeness
    ctx = 65.0
    if starts_mid_sentence(text): ctx -= 20
    if ends_incomplete(text): ctx -= 25
    if sil["leading_silence"] > 1.5: ctx -= 10
    if sil["trailing_silence"] > 1.5: ctx -= 10
    if sil["coverage"] < 0.35: ctx -= 20
    if sq["segment_count"] == 0: ctx -= 30
    if sentence_complete(text): ctx += 10
    ctx = _clamp(ctx)

    # 6 Speech quality (measured from transcript timing/word counts)
    speech = 60.0
    if not sq["has_speech"]: speech -= 45
    if sq["words_per_second"] < 0.5: speech -= 20
    if sq["words_per_second"] > 4.5: speech -= 10
    if sq["long_pauses"] >= 2: speech -= 15
    if sq["long_pauses"] == 1: speech -= 5
    if sq["segment_count"] > 0: speech += 10
    speech = _clamp(speech)

    # 7 Visual quality (measured when available: motion/brightness/black frames + scene hits)
    visual_score = 55.0
    scene_hits = [sc for sc in scenes if not (float(sc.get('end',0)) < start_s or float(sc.get('start',0)) > end_s)]
    if len(scene_hits) >= 1: visual_score += 8
    if len(scene_hits) >= 3: visual_score += 8
    if dur > 75: visual_score -= 10
    if visual and isinstance(visual, dict) and visual.get('available'):
        m = visual.get('measured', {})
        h = visual.get('heuristic', {})
        if h.get('visually_dynamic'): visual_score += 10
        if h.get('is_dark'): visual_score -= 10
        if h.get('has_black_frames'): visual_score -= 15
        if m.get('avg_motion',0) < 1.0: visual_score -= 5
        if m.get('scene_change_count',0) >= 2: visual_score += 5
    visual_score = _clamp(visual_score)

    # 8 Ending quality
    ending = 55.0
    if sentence_complete(text): ending += 20
    if ends_incomplete(text): ending -= 30
    tail = text.lower()[-80:]
    if any(k in tail for k in ["thanks","follow","subscribe","that's it","so remember","in short","key takeaway","conclusion"]):
        ending += 10
    if sil["trailing_silence"] > 2.0: ending -= 10
    ending = _clamp(ending)

    # 9 Standalone value
    standalone = 45.0
    standalone += (ctx - 50) * 0.25
    standalone += (info - 50) * 0.2
    standalone += (hook - 50) * 0.15
    if words < 12: standalone -= 15
    if starts_mid_sentence(text) or ends_incomplete(text): standalone -= 10
    standalone = _clamp(standalone)

    dims = {
        "hook_strength": round(hook,2),
        "information_value": round(info,2),
        "emotional_value": round(emo,2),
        "storytelling": round(story,2),
        "context_completeness": round(ctx,2),
        "speech_quality": round(speech,2),
        "visual_quality": round(visual_score,2),
        "ending_quality": round(ending,2),
        "standalone_value": round(standalone,2),
    }

    # Optional Ollama semantic hints (bounded, advisory only)
    semantic_used = False
    if semantic and isinstance(semantic, dict):
        semantic_used = True
        # small bounded adjustments
        for k in dims:
            if k in semantic:
                try:
                    adj = float(semantic[k])
                    dims[k] = round(_clamp(dims[k] + max(-10, min(10, adj))),2)
                except Exception:
                    pass

    overall = sum(dims[k] * weights[k] for k in weights) / 100.0
    overall = round(_clamp(overall), 2)

    weaknesses = []
    if starts_mid_sentence(text): weaknesses.append("May start mid-sentence / missing opening context")
    if ends_incomplete(text): weaknesses.append("May end abruptly or mid-thought")
    if sil["leading_silence"] > 1.5: weaknesses.append("Leading silence/pause")
    if sil["trailing_silence"] > 1.5: weaknesses.append("Trailing silence/pause")
    if not sq["has_speech"]: weaknesses.append("Little/no speech detected")
    if sq["long_pauses"] >= 2: weaknesses.append("Contains long pauses")
    if dur < 10: weaknesses.append("Very short; may lack context")
    if dur > 75: weaknesses.append("Long clip; may lose focus")
    if words < 12: weaknesses.append("Low transcript content")

    # Transcript intelligence extras (heuristic)
    if rep.get("repeated"):
        weaknesses.append("Repeated wording detected (lexical heuristic)")
    if qa.get("qa_pair"):
        hooks = hooks + ["qa_pair"] if "qa_pair" not in hooks else hooks
    if topic.get("topic_shift"):
        weaknesses.append("Possible topic shift inside window (lexical overlap heuristic)")

    # Analysis coverage / confidence (separate from clip quality score)
    visual_available = bool(visual and visual.get('available'))
    coverage = {
        "transcript": "mock" if is_mock_transcript else ("real" if sq["segment_count"] > 0 else "none"),
        "timestamps": bool(sq["segment_count"] > 0),
        "visual": "measured" if visual_available else "unavailable",
        "semantic": "advisory" if semantic_used else "none",
    }
    confidence = 35.0
    if coverage["transcript"] == "real": confidence += 25
    if coverage["transcript"] == "mock": confidence += 5
    if sq["has_speech"]: confidence += 10
    if sil["coverage"] > 0.5: confidence += 10
    if visual_available: confidence += 10
    if semantic_used: confidence += 5
    if words < 10: confidence -= 10
    if rep.get("repeated"): confidence -= 5
    confidence = round(_clamp(confidence), 1)

    # Explanation
    top_dims = sorted(dims.items(), key=lambda x: x[1], reverse=True)[:3]
    explanation_parts = [f"Top signals: {', '.join(f'{k.replace('_',' ')} {v:.0f}' for k,v in top_dims)}."]
    if hooks: explanation_parts.append(f"Hook cues: {', '.join(hooks[:4])}.")
    if qa.get("qa_pair"): explanation_parts.append("Q&A structure detected (heuristic).")
    if emotions: explanation_parts.append(f"Emotion cues (text-inferred): {', '.join(emotions[:3])}.")
    if not hooks and not emotions: explanation_parts.append("No strong hook/emotion keywords detected; scored mainly on structure/speech/visual signals.")
    if visual_available:
        vm = (visual or {}).get('measured', {})
        explanation_parts.append(f"Visual (measured): motion {vm.get('avg_motion')}, brightness {vm.get('avg_brightness')}, black_ratio {vm.get('black_frame_ratio')}.")
    else:
        explanation_parts.append("Visual analysis unavailable.")
    if semantic_used: explanation_parts.append("Ollama semantic hint applied (advisory, bounded).")
    if weaknesses: explanation_parts.append("Weaknesses: " + "; ".join(weaknesses[:3]) + ".")
    if is_mock_transcript: explanation_parts.append("Transcript is MOCK (synthetic test); not real speech understanding.")

    hook_type = hooks[0] if hooks else ("question" if "?" in text else "none")

    return {
        "overall_score": overall,
        "dimension_scores": dims,
        "weights": weights,
        "hook_type": hook_type,
        "hooks_detected": hooks,
        "emotions_detected": emotions,
        "measured_signals": {
            "word_count": words,
            "words_per_second": sq["words_per_second"],
            "long_pauses": sq["long_pauses"],
            "segment_count": sq["segment_count"],
            "transcript_coverage": sil["coverage"],
            "leading_silence_s": sil["leading_silence"],
            "trailing_silence_s": sil["trailing_silence"],
            "scene_overlaps": len([sc for sc in scenes if not (float(sc.get('end',0)) < start_s or float(sc.get('start',0)) > end_s)]),
            "visual_available": visual_available,
            "visual_motion": ((visual or {}).get('measured') or {}).get('avg_motion'),
            "visual_brightness": ((visual or {}).get('measured') or {}).get('avg_brightness'),
            "visual_black_frame_ratio": ((visual or {}).get('measured') or {}).get('black_frame_ratio'),
            "repetition_ratio": rep.get("repeat_ratio"),
            "qa_pair": qa.get("qa_pair"),
            "topic_shift": topic.get("topic_shift"),
        },
        "analysis_coverage": coverage,
        "confidence": confidence,
        "confidence_note": "Heuristic confidence (not clip quality). Reflects evidence availability: real transcript/timestamps, visual analysis, semantic advisory.",
        "weaknesses": weaknesses,
        "explanation": " ".join(explanation_parts),
        "semantic_used": semantic_used,
        "is_mock_transcript": is_mock_transcript,
    }
