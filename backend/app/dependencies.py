"""Centralized FastAPI dependency injection providers adhering to Hexagonal Ports."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Request

from backend.app.schemas import ApiProblemError
from edge.config import EdgeSettings
from edge.ports.storage_port import MissionRepository, SyncQueuePort

OPERATOR_COOKIE_NAME = "aeroguard_operator"
_COOKIE_DOMAIN_TAG = b"aeroguard-galodo-operator-session-v2"
_DEFAULT_SESSION_TTL_SEC = 12 * 3600
_MAX_LOGIN_ATTEMPTS = 5
_LOGIN_WINDOW_SEC = 60.0

_AUTH_LOCK = threading.Lock()
_REVOKED_TOKENS: dict[str, int] = {}
_FAILED_LOGINS: dict[str, deque[float]] = defaultdict(deque)


def _sign_session_payload(operator_pin: str, payload: str) -> str:
    key = hashlib.sha256(operator_pin.encode("utf-8") + _COOKIE_DOMAIN_TAG).digest()
    return hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def compute_operator_cookie_value(
    operator_pin: str,
    *,
    ttl_seconds: int = _DEFAULT_SESSION_TTL_SEC,
) -> str:
    """Derive a signed, expiring, nonced session token bound to configured operator PIN."""
    exp_ts = int(time.time()) + int(ttl_seconds)
    nonce = secrets.token_hex(16)
    payload = f"{exp_ts}.{nonce}"
    sig = _sign_session_payload(operator_pin, payload)
    return f"{payload}.{sig}"


def revoke_operator_token(token: str) -> None:
    """Invalidate a session token server-side until its natural expiry."""
    if not token:
        return
    now = int(time.time())
    parts = token.split(".", 2)
    exp_ts = int(parts[0]) if len(parts) == 3 and parts[0].isdigit() else now + _DEFAULT_SESSION_TTL_SEC
    with _AUTH_LOCK:
        for k, v in list(_REVOKED_TOKENS.items()):
            if v < now:
                _REVOKED_TOKENS.pop(k, None)
        _REVOKED_TOKENS[token] = exp_ts


def is_token_valid(token: str, operator_pin: str) -> bool:
    """Verify token signature, expiration timestamp, and server-side revocation."""
    if not token or not operator_pin:
        return False
    parts = token.split(".", 2)
    if len(parts) != 3:
        return False
    exp_str, nonce, sig = parts
    if not exp_str.isdigit() or not nonce:
        return False
    if int(exp_str) < int(time.time()):
        return False
    with _AUTH_LOCK:
        if token in _REVOKED_TOKENS:
            return False
    expected_sig = _sign_session_payload(operator_pin, f"{exp_str}.{nonce}")
    return hmac.compare_digest(sig, expected_sig)


def check_login_rate_limit(client_key: str) -> None:
    """Enforce sliding-window brute-force protection on /auth/login."""
    now = time.monotonic()
    with _AUTH_LOCK:
        q = _FAILED_LOGINS[client_key]
        while q and (now - q[0]) > _LOGIN_WINDOW_SEC:
            q.popleft()
        if len(q) >= _MAX_LOGIN_ATTEMPTS:
            raise ApiProblemError(
                status=429,
                title="Terlalu Banyak Percobaan Login",
                detail="Percobaan PIN ditangguhkan sementara selama 60 detik demi keamanan posko.",
                problem_type="https://aeroguard.local/problems/too-many-login-attempts",
            )


def record_failed_login(client_key: str) -> None:
    now = time.monotonic()
    with _AUTH_LOCK:
        q = _FAILED_LOGINS[client_key]
        q.append(now)


def reset_login_rate_limit(client_key: str) -> None:
    with _AUTH_LOCK:
        _FAILED_LOGINS.pop(client_key, None)


def is_operator_authenticated(request: Request, settings: EdgeSettings) -> bool:
    """Return True when operator auth is disabled or request carries a valid signed HttpOnly cookie."""
    pin = settings.operator_pin.strip()
    if not pin:
        return True
    token = request.cookies.get(OPERATOR_COOKIE_NAME, "")
    return is_token_valid(token, pin)


def get_repo(request: Request) -> MissionRepository:
    """Return the configured MissionRepository port from app state."""
    return request.app.state.repo


def get_sync_queue(request: Request) -> SyncQueuePort:
    """Return the configured SyncQueuePort from app state."""
    return request.app.state.repo


def get_settings(request: Request) -> EdgeSettings:
    """Return validated EdgeSettings from app state."""
    return request.app.state.settings


def require_operator(
    request: Request,
    settings: EdgeSettings = Depends(get_settings),
) -> None:
    """Enforce operator HttpOnly session cookie on mutating endpoints when OPERATOR_PIN is set."""
    if not is_operator_authenticated(request, settings):
        raise ApiProblemError(
            status=401,
            title="Autentikasi Operator Diperlukan",
            detail="Masukkan PIN Operator Posko terlebih dahulu untuk mengunggah, memverifikasi, atau menghapus misi.",
            problem_type="https://aeroguard.local/problems/operator-auth-required",
        )
