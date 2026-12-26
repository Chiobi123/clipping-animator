# Netlify Deployment (Frontend Dashboard)

## What is deployed
- **Netlify hosts:** static frontend dashboard only (`frontend/`: HTML/CSS/JS).
- **Local machine hosts:** FastAPI backend, FFmpeg, Faster-Whisper, Ollama, DB, storage, processing pipeline.
- **GitHub:** source of truth (`main`).

## Netlify settings
- Build command: *(none)*
- Publish directory: `frontend`
- Config file: `netlify.toml`

## Frontend behavior
- On `localhost/127.0.0.1`: uses same-origin API (`http://127.0.0.1:8765`) — normal local mode.
- On Netlify/static host: defaults to **disconnected/demo mode** (no backend calls succeed unless a secure approved API base is configured). UI shows "Local processing engine not connected" and disables processing actions. No fake processing results.

## Secure connection architecture (recommended, not implemented)
Do **not** expose local FastAPI directly to public internet and do **not** use an unauthenticated tunnel.

Approved future options (require explicit setup):
- Authenticated, access-controlled tunnel/VPN (e.g. Cloudflare Access/ZTNA, Tailscale) with allowlist + auth.
- A small authenticated gateway API with strict CORS allowlist, token auth, rate limits, and no direct DB/storage exposure.

When approved, set frontend `API_BASE_URL` (and backend `CORS_ORIGINS`) to the secure endpoint only.

## Security
- No secrets in frontend JS.
- No DB/media/models uploaded.
- CORS default is localhost-only in backend.
- 30GB storage guard unchanged.

## Deploy (manual/CLI)
If Netlify CLI is authenticated and target site is unambiguous:
```bat
netlify deploy --prod --dir=frontend
```
Or connect the GitHub repo in Netlify UI to `main` with publish dir `frontend`.

## Limitations
- Deployed dashboard cannot process videos unless securely connected to local backend.
- No public backend, no real footage processing, no model hosting.