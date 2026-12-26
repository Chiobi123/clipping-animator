from __future__ import annotations
import json, urllib.request

def _ollama_generate(base_url: str, model: str, prompt: str, timeout: int = 20) -> str | None:
    try:
        payload = json.dumps({"model": model, "prompt": prompt, "stream": False, "options": {"num_predict": 180}}).encode('utf-8')
        req = urllib.request.Request(base_url.rstrip('/') + '/api/generate', data=payload, headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode('utf-8', errors='ignore'))
            return (data.get('response') or '').strip()
    except Exception:
        return None

def generate_metadata(base_url: str, model: str, clip_text: str, video_name: str, rank: int) -> dict:
    prompt = f"""Write short social metadata for a video clip.
Video: {video_name}
Clip text: {clip_text[:500]}
Return JSON with keys: title, description, hashtags (array of 5 hashtags).
Keep it clean and factual."""
    resp = _ollama_generate(base_url, model, prompt)
    if resp:
        # try parse JSON from response
        try:
            start = resp.find('{'); end = resp.rfind('}')
            if start != -1 and end != -1:
                obj = json.loads(resp[start:end+1])
                title = str(obj.get('title','')).strip()[:120]
                desc = str(obj.get('description','')).strip()[:500]
                tags = obj.get('hashtags') or []
                if isinstance(tags, list):
                    tags = [str(t).strip() for t in tags if str(t).strip()][:8]
                if title:
                    return {"title": title, "description": desc or title, "hashtags": tags or ["#clip","#video"], "source": f"ollama:{model}"}
        except Exception:
            pass
        # use raw text as title-ish
        line = resp.splitlines()[0].strip()[:120]
        if line:
            return {"title": line, "description": resp[:400], "hashtags": ["#clip","#video","#shorts"], "source": f"ollama:{model}"}

    # fallback template
    base = (clip_text or video_name or "Video clip").strip()
    title = (base[:70] + ("..." if len(base) > 70 else "")) or f"Clip {rank}"
    return {
        "title": title,
        "description": f"Clip {rank} from {video_name}. {base[:200]}".strip(),
        "hashtags": ["#video", "#clips", "#shorts", "#content", "#capcut"],
        "source": "template"
    }
