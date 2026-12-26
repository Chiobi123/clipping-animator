"""Social integration foundations (no real account connections).

This module defines provider metadata/capability boundaries only.
No OAuth, no publishing, no credentials stored, no paid services required.
"""
from __future__ import annotations

PROVIDERS = {
    "youtube": {
        "name": "YouTube",
        "status": "not_connected",
        "capabilities": ["video_upload", "shorts"],  # potential; not enabled
        "auth": "oauth2_required",
        "notes": "Integration not connected. Requires user-provided OAuth credentials and explicit approval before any publish action.",
    },
    "tiktok": {
        "name": "TikTok",
        "status": "not_connected",
        "capabilities": ["video_upload"],
        "auth": "oauth2_required",
        "notes": "Integration not connected. Requires user-provided credentials/app approval.",
    },
    "instagram": {
        "name": "Instagram",
        "status": "not_connected",
        "capabilities": ["reels_publish"],
        "auth": "oauth2_required",
        "notes": "Integration not connected. Requires Meta app credentials and explicit approval.",
    },
}

def list_providers():
    return [{"id": k, **v} for k, v in PROVIDERS.items()]
