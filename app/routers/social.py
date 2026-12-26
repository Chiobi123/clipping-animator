from __future__ import annotations
from fastapi import APIRouter, HTTPException
from ..services.social import list_providers, PROVIDERS

router = APIRouter()

@router.get('/api/social/providers')
def providers():
    return {"providers": list_providers(), "publishing_enabled": False}

@router.get('/api/social/accounts')
def accounts():
    # No real accounts connected. Foundation only.
    return []

@router.post('/api/social/connect/{provider}')
def connect(provider: str):
    if provider not in PROVIDERS:
        raise HTTPException(404, 'Unknown provider')
    raise HTTPException(501, 'Social account connection is not enabled. External OAuth/credentials require user action and are intentionally not configured.')
