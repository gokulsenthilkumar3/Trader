import base64
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import time
import uuid

from fastapi import Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AuditLog

PBKDF2_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    """Hash a password with per-user random salt using PBKDF2-HMAC-SHA256."""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time password check against PBKDF2-HMAC-SHA256 stored hash."""
    parts = (stored_hash or "").split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt, expected_hex = parts
    try:
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    except ValueError:
        return False
    return hmac.compare_digest(dk.hex(), expected_hex)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(
    *,
    user_id: str,
    org_id: str,
    role: str,
    expires_in_sec: int = 3600,
) -> str:
    """Issue a signed HS256 JWT token carrying verified tenant and role claims."""
    now = int(time.time())
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": user_id,
                "org_id": org_id,
                "role": role.lower(),
                "iss": settings.jwt_issuer,
                "aud": settings.jwt_audience,
                "iat": now,
                "exp": now + expires_in_sec,
            },
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(settings.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_and_verify_bearer_token(token: str) -> dict:
    """Validate HS256 signature, issuer, audience, and expiry for Bearer JWTs."""
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=401, detail="Malformed Bearer token.")
    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64))
        payload = json.loads(_b64url_decode(payload_b64))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid Bearer token encoding.") from exc

    if header.get("alg") != "HS256":
        raise HTTPException(status_code=401, detail="Unsupported JWT signing algorithm.")

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(settings.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid Bearer signature encoding.") from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise HTTPException(status_code=401, detail="Invalid Bearer token signature.")

    now = int(time.time())
    if int(payload.get("exp", 0)) < now:
        raise HTTPException(status_code=401, detail="Bearer token has expired.")
    if payload.get("iss") != settings.jwt_issuer or payload.get("aud") != settings.jwt_audience:
        raise HTTPException(status_code=401, detail="Invalid token issuer or audience.")
    return payload


class ActorContext(BaseModel):
    """OIDC-compatible organization & role context extracted per request."""

    user_id: str = "demo_user"
    org_id: str = "comp_in_kovai_motors"
    role: str = "exporter"  # exporter | importer | analyst | admin
    auth_method: str = "demo_headers"


def get_actor_context(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_org_id: str | None = Header(default=None),
    x_role: str | None = Header(default=None),
) -> ActorContext:
    """Resolve actor context from verified OIDC/JWT Bearer token or gated demo headers."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        claims = decode_and_verify_bearer_token(token)
        return ActorContext(
            user_id=str(claims.get("sub") or "oidc_user"),
            org_id=str(claims.get("org_id") or ""),
            role=str(claims.get("role") or "exporter").lower(),
            auth_method="jwt_bearer",
        )

    if settings.auth_mode == "jwt_strict":
        raise HTTPException(
            status_code=401,
            detail="Authentication required: supply a valid Authorization: Bearer <jwt> token.",
        )

    return ActorContext(
        user_id=x_user_id or "demo_user",
        org_id=x_org_id or "comp_in_kovai_motors",
        role=(x_role or "exporter").lower(),
        auth_method="demo_headers",
    )


def assert_org_access(actor: ActorContext, allowed_org_ids: set[str], action_label: str) -> None:
    """Enforce tenant isolation against BOLA/IDOR unless actor is platform admin."""
    if actor.role == "admin":
        return
    if actor.org_id not in allowed_org_ids:
        raise HTTPException(
            status_code=403,
            detail=f"Forbidden (tenant isolation): organization '{actor.org_id}' cannot {action_label}.",
        )


def write_audit_log(
    db: Session,
    actor: ActorContext,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict | None = None,
) -> None:
    """Append an immutable audit log record for sensitive trade/KYB actions."""
    db.add(
        AuditLog(
            id=f"aud_{uuid.uuid4().hex[:10]}",
            actor_user_id=actor.user_id,
            actor_org_id=actor.org_id,
            actor_role=actor.role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            created_at=datetime.now(timezone.utc),
        )
    )


class InMemoryRateLimiter:
    """Simple sliding-window per-IP rate limiter for API protection."""

    def __init__(self, max_per_minute: int = 180) -> None:
        self.max_per_minute = max_per_minute
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        cutoff = now - 60.0
        recent = [t for t in self._hits[ip] if t >= cutoff]
        if len(recent) >= self.max_per_minute:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Retry shortly.")
        recent.append(now)
        self._hits[ip] = recent


class LoginThrottle:
    """Per (email, IP) failed-login lockout to slow credential stuffing / brute force."""

    def __init__(self, max_failures: int = 5, window_sec: int = 900) -> None:
        self.max_failures = max_failures
        self.window_sec = window_sec
        self._failures: dict[str, list[float]] = defaultdict(list)

    def _key(self, email: str, request: Request) -> str:
        ip = request.client.host if request.client else "unknown"
        return f"{email.strip().lower()}|{ip}"

    def check(self, email: str, request: Request) -> None:
        key = self._key(email, request)
        cutoff = time.monotonic() - self.window_sec
        self._failures[key] = [t for t in self._failures[key] if t >= cutoff]
        if len(self._failures[key]) >= self.max_failures:
            raise HTTPException(status_code=429, detail="Too many failed sign-in attempts. Try again later.")

    def record_failure(self, email: str, request: Request) -> None:
        self._failures[self._key(email, request)].append(time.monotonic())

    def reset(self, email: str, request: Request) -> None:
        self._failures.pop(self._key(email, request), None)


login_throttle = LoginThrottle()
