from __future__ import annotations
from fastapi import APIRouter, HTTPException, Request, Form, Response
from ..services.auth import create_user, authenticate_user, create_session, revoke_session, require_user, auth_enabled, get_current_user, rate_limit
import json
from ..db import q1, q, ex, now

router = APIRouter()

@router.get('/api/auth/status')
def auth_status(request: Request):
    enabled = auth_enabled()
    user = None
    try:
        user = get_current_user(request)
    except Exception:
        user = None
    return {"auth_enabled": enabled, "user": {"id": user.get('id'), "email": user.get('email'), "role": user.get('role')} if user else None}

@router.post('/api/auth/register')
def register(request: Request, response: Response, email: str = Form(...), password: str = Form(...)):
    rate_limit(f"reg:{request.client.host if request.client else 'x'}", 10, 600)
    # Bootstrap: first user can register; afterwards require explicit local/admin flow.
    if auth_enabled() and q1("SELECT COUNT(*) as n FROM users")['n'] > 0:
        # allow registration only when no session? keep simple: disallow open registration once users exist
        raise HTTPException(403, 'Registration disabled. Ask an admin to create users.')
    try:
        user_id = create_user(email, password, role='admin' if q1("SELECT COUNT(*) as n FROM users")['n'] == 0 else 'user')
    except ValueError as e:
        raise HTTPException(400, str(e))
    token = create_session(user_id)
    response.set_cookie('avcs_session', token, httponly=True, samesite='lax', secure=False, path='/')
    return {"ok": True, "user_id": user_id}

@router.post('/api/auth/login')
def login(request: Request, response: Response, email: str = Form(...), password: str = Form(...)):
    rate_limit(f"login:{request.client.host if request.client else 'x'}:{(email or '').lower().strip()}", 10, 300)
    user = authenticate_user(email, password)
    if not user:
        raise HTTPException(401, 'Invalid credentials')
    token = create_session(user['id'])
    response.set_cookie('avcs_session', token, httponly=True, samesite='lax', secure=False, path='/')
    return {"ok": True, "user": {"id": user['id'], "email": user['email'], "role": user['role']}}

@router.post('/api/auth/logout')
def logout(request: Request, response: Response):
    token = request.cookies.get('avcs_session')
    if token:
        revoke_session(token)
    response.delete_cookie('avcs_session')
    return {"ok": True}

@router.get('/api/auth/me')
def me(request: Request):
    user = require_user(request)
    return {"user": user}


def _audit(actor_id, action, target_type=None, target_id=None, detail=None):
    try:
        ex("INSERT INTO audit_logs(actor_user_id,action,target_type,target_id,detail_json,created_at) VALUES (?,?,?,?,?,?)",
           (actor_id, action, target_type, str(target_id) if target_id is not None else None, json.dumps(detail or {}, ensure_ascii=False), now()))
    except Exception:
        pass

def _require_admin(request: Request):
    user = require_user(request)
    if user.get('role') != 'admin':
        raise HTTPException(403, 'Admin access required')
    return user

@router.get('/api/auth/users')
def list_users(request: Request):
    _require_admin(request)
    return q("SELECT id,email,role,is_active,created_at FROM users ORDER BY id ASC")

@router.post('/api/auth/users')
def admin_create_user(request: Request, email: str = Form(...), password: str = Form(...), role: str = Form('user')):
    admin = _require_admin(request)
    rate_limit(f"admin_create:{request.client.host if request.client else 'x'}", 20, 600)
    role = role if role in ('user','admin') else 'user'
    try:
        user_id = create_user(email, password, role=role)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _audit(admin.get('id'), 'user.create', 'user', user_id, {'email': email.strip().lower(), 'role': role})
    return {"ok": True, "user_id": user_id, "email": email.strip().lower(), "role": role}

@router.post('/api/auth/users/{user_id}/disable')
def disable_user(user_id: int, request: Request):
    admin = _require_admin(request)
    if int(admin.get('id') or 0) == int(user_id):
        raise HTTPException(400, 'Cannot disable your own account')
    u = q1("SELECT * FROM users WHERE id=?", (user_id,))
    if not u: raise HTTPException(404, 'User not found')
    ex("UPDATE users SET is_active=0 WHERE id=?", (user_id,))
    # revoke sessions
    ex("UPDATE sessions SET revoked=1 WHERE user_id=?", (user_id,))
    _audit(admin.get('id'), 'user.disable', 'user', user_id, {'email': u.get('email')})
    return {"ok": True}

@router.post('/api/auth/users/{user_id}/enable')
def enable_user(user_id: int, request: Request):
    admin = _require_admin(request)
    u = q1("SELECT * FROM users WHERE id=?", (user_id,))
    if not u: raise HTTPException(404, 'User not found')
    ex("UPDATE users SET is_active=1 WHERE id=?", (user_id,))
    _audit(admin.get('id'), 'user.enable', 'user', user_id, {'email': u.get('email')})
    return {"ok": True}

@router.post('/api/auth/users/{user_id}/reset-password')
def admin_reset_password(user_id: int, request: Request, new_password: str = Form(...)):
    admin = _require_admin(request)
    rate_limit(f"reset:{request.client.host if request.client else 'x'}", 10, 600)
    u = q1("SELECT * FROM users WHERE id=?", (user_id,))
    if not u: raise HTTPException(404, 'User not found')
    if not new_password or len(new_password) < 8:
        raise HTTPException(400, 'Password must be at least 8 characters')
    if len(new_password) > 256:
        raise HTTPException(400, 'Password too long')
    from ..services.auth import hash_password
    ex("UPDATE users SET password_hash=? WHERE id=?", (hash_password(new_password), user_id))
    ex("UPDATE sessions SET revoked=1 WHERE user_id=?", (user_id,))
    _audit(admin.get('id'), 'user.password_reset', 'user', user_id, {'email': u.get('email')})
    return {"ok": True}

@router.get('/api/auth/audit')
def list_audit(request: Request):
    _require_admin(request)
    return q("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200")
