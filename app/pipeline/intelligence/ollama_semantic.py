from __future__ import annotations
import json, urllib.request


def _get_json(url: str, timeout: int = 3):
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _post_json(url: str, payload: dict, timeout: int = 15):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def ollama_available(base_url: str, model: str) -> tuple[bool, str]:
    # Provider abstraction: allow disabling without breaking pipeline.
    try:
        from ...config import settings
        if getattr(settings, 'ai_llm_provider', 'ollama_optional') == 'none':
            return False, 'AI_LLM_PROVIDER=none'
    except Exception:
        pass
    try:
        data = _get_json(base_url.rstrip('/') + '/api/tags', timeout=3)
        models = [m.get('name') for m in data.get('models', [])]
        if model in models or any((m or '').startswith(model + ':') or (m or '') == model for m in models):
            return True, "ok"
        # if any model exists, still ok but note mismatch; caller can decide
        if models:
            return True, f"configured model not found, available={models[:3]}"
        return False, "no models"
    except Exception as e:
        return False, str(e)[:120]


def semantic_hint(base_url: str, model: str, text: str, timeout_s: int = 120) -> dict | None:
    """Return small advisory score adjustments or None. Bounded and safe.

    Advisory only (never overwrites measured signals). On this CPU-only hardware
    llama3.2:3b can take ~60-120s; caller should limit to 1 request per job.
    """
    text = (text or "").strip()[:600]
    if len(text) < 20:
        return None
    ok, _ = ollama_available(base_url, model)
    if not ok:
        return None
    prompt = (
        "Return JSON only (no prose) with integer adjustments -10..10 for keys: "
        "hook_strength, information_value, emotional_value, storytelling, context_completeness, standalone_value. "
        "Be conservative; use 0 when unsure.\nExcerpt:\n" + text
    )
    try:
        data = _post_json(base_url.rstrip('/') + '/api/generate', {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"num_predict": 80, "temperature": 0.1},
        }, timeout=timeout_s)
        resp = (data.get('response') or '').strip()
        start = resp.find('{'); end = resp.rfind('}')
        if start == -1 or end == -1:
            return None
        obj = json.loads(resp[start:end+1])
        allowed = {"hook_strength", "information_value", "emotional_value", "storytelling", "context_completeness", "standalone_value"}
        out = {}
        for k, v in obj.items():
            if k in allowed:
                try:
                    out[k] = max(-10, min(10, int(float(v))))
                except Exception:
                    pass
        return out or None
    except Exception:
        return None
