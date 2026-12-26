from __future__ import annotations
import hashlib, hmac, os, secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import HTTPException, Request
from ..db import q1, ex, now
from ..config import settings

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)

def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 200_000)
    return 'pbkdf2_sha256$200000$' + salt.hex() + '$' + dk.hex()

def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split('$', 3)
        if algo != 'pbkdf2_sha256': return False
        dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False

def create_user(email: str, password: str, role: str = 'user') -> int:
    email = (email or '').strip().lower()
    if not email or '@' not in email: raise ValueError('Valid email required')
    if not password or len(password) < 8: raise ValueError('Password must be at least 8 characters')
    if len(password) > 256: raise ValueError('Password too long')
    existing = q1("SELECT id FROM users WHERE email=?", (email,))
    if existing: raise ValueError('User already exists')
    return ex("INSERT INTO users(email,password_hash,role,is_active,created_at) VALUES (?,?,?,?,?)",
              (email, hash_password(password), role, 1, now()))

def authenticate_user(email: str, password: str) -> Optional[dict]:
    email = (email or '').strip().lower()
    user = q1("SELECT * FROM users WHERE email=? AND is_active=1", (email,))
    if not user: return None
    if not verify_password(password or '', user['password_hash']): return None
    return user

def create_session(user_id: int, hours: int = 24*7) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    expires = _iso(_utcnow() + timedelta(hours=hours))
    ex("INSERT INTO sessions(user_id,token_hash,created_at,expires_at,revoked) VALUES (?,?,?,?,0)",
       (user_id, token_hash, now(), expires))
    return token

def revoke_session(token: str) -> None:
    token_hash = hashlib.sha256((token or '').encode('utf-8')).hexdigest()
    ex("UPDATE sessions SET revoked=1 WHERE token_hash=?", (token_hash,))

def get_user_by_token(token: str) -> Optional[dict]:
    if not token: return None
    token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    row = q1("""SELECT s.*, u.email, u.role, u.is_active FROM sessions s
                JOIN users u ON u.id=s.user_id
                WHERE s.token_hash=? AND s.revoked=0""", (token_hash,))
    if not row: return None
    try:
        exp = datetime.strptime(row['expires_at'], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if exp < _utcnow(): return None
    except Exception:
        return None
    if not row.get('is_active'): return None
    return {"id": row["user_id"], "email": row["email"], "role": row["role"]}

def auth_enabled() -> bool:
    # Enabled explicitly, or automatically when any user exists.
    if os.getenv('AUTH_ENABLED', '').lower() in ('1','true','yes'): return True
    return q1("SELECT COUNT(*) as n FROM users")["n"] > 0

def get_current_user(request: Request, authorization: Optional[str] = None) -> Optional[dict]:
    token = None
    auth = authorization or request.headers.get('authorization')
    if auth and auth.lower().startswith('bearer '):
        token = auth.split(' ',1)[1].strip()
    if not token:
        token = request.cookies.get('avcs_session')
    user = get_user_by_token(token) if token else None
    if user:
        return user
    # Local single-user compatibility mode: no auth configured => allow anonymous local owner.
    if not auth_enabled():
        return {"id": None, "email": "local@localhost", "role": "local"}
    raise HTTPException(401, "Authentication required")

def require_user(request: Request, authorization: Optional[str] = None) -> dict:
    user = get_current_user(request, authorization)
    if not user:
        raise HTTPException(401, "Authentication required")
    return user


def owner_where(user: Optional[dict], table_alias: str = "") -> tuple[str, tuple]:
    """Return SQL WHERE fragment and args for ownership isolation.
    Local mode (auth disabled / no real user id) => no filter.
    Authenticated user => only own rows (owner_user_id == user.id).
    Admin also sees legacy NULL-owner rows for bootstrap/migration."""
    if not user or user.get('id') is None:
        return "1=1", tuple()
    col = f"{table_alias}.owner_user_id" if table_alias else "owner_user_id"
    if user.get('role') == 'admin':
        return f"({col} = ? OR {col} IS NULL)", (int(user['id']),)
    return f"{col} = ?", (int(user['id']),)


def assert_owner(row: Optional[dict], user: Optional[dict], label: str = "Resource"):
    if not row:
        raise HTTPException(404, f"{label} not found")
    if not user or user.get('id') is None:
        return row
    owner = row.get('owner_user_id')
    # When auth is enabled, legacy NULL-owner rows are not exposed to normal users.
    if owner is None:
        if user.get('role') == 'admin':
            return row
        raise HTTPException(404, f"{label} not found")
    if int(owner) != int(user['id']):
        raise HTTPException(404, f"{label} not found")
    return row

# simple in-memory rate limit (best-effort, local)
_rl = {}
def rate_limit(key: str, limit: int, window_s: int):
    import time
    now_ts = time.time()
    bucket = _rl.get(key, [])
    bucket = [t for t in bucket if now_ts - t < window_s]
    if len(bucket) >= limit:
        raise HTTPException(429, "Too many requests. Please wait and try again.")
    bucket.append(now_ts)
    _rl[key] = bucket
