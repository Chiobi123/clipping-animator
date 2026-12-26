from __future__ import annotations

# Configurable weights (sum to 100). Heuristic/AI-assisted scores, NOT virality measurements.
DEFAULT_WEIGHTS = {
    "hook_strength": 15,
    "information_value": 15,
    "emotional_value": 10,
    "storytelling": 10,
    "context_completeness": 15,
    "speech_quality": 10,
    "visual_quality": 5,
    "ending_quality": 10,
    "standalone_value": 10,
}

PREFERENCE_PROFILES = {
    "general": {},
    "educational": {"information_value": 20, "hook_strength": 12, "emotional_value": 6, "storytelling": 8},
    "motivational": {"emotional_value": 16, "hook_strength": 16, "information_value": 12, "storytelling": 12},
    "entertainment": {"hook_strength": 18, "emotional_value": 16, "ending_quality": 12, "information_value": 8},
    "storytelling": {"storytelling": 20, "ending_quality": 14, "context_completeness": 16, "hook_strength": 12},
    "podcast": {"information_value": 18, "context_completeness": 18, "speech_quality": 14, "visual_quality": 2},
    "interview": {"information_value": 18, "context_completeness": 18, "hook_strength": 12, "speech_quality": 12},
    "documentary": {"information_value": 20, "storytelling": 14, "context_completeness": 16, "emotional_value": 8},
    "business": {"information_value": 20, "hook_strength": 14, "standalone_value": 12, "emotional_value": 6},
}

def weights_for(preference: str = "general") -> dict[str, float]:
    base = DEFAULT_WEIGHTS.copy()
    override = PREFERENCE_PROFILES.get((preference or "general").lower(), {})
    base.update(override)
    total = sum(base.values()) or 1
    # normalize to 100
    return {k: round(v * 100 / total, 3) for k, v in base.items()}
