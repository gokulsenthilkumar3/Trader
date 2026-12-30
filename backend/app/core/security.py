import base64
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import time
import uuid

from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.db.models import AuditLog, Company, IntegrationSetting, OrganizationUser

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
    token_version: int | None = None,
    auth_time: int | None = None,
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
                "auth_time": auth_time if auth_time is not None else now,  # when the password was last entered
                "exp": now + expires_in_sec,
                **({"tv": token_version} if token_version is not None else {}),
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
    auth_time: int | None = None


API_KEY_PREFIX = "tb_live_"
# Read-only business data. Settings, team, audit and billing hold secrets or personal data, so keys never reach them.
API_KEY_PATHS = ("/orders", "/rfqs", "/alerts", "/documents", "/notifications", "/messages", "/companies", "/reports")


def _actor_from_api_key(key: str, request: Request | None, db: Session) -> ActorContext:
    item = (db.query(IntegrationSetting)
            .filter(IntegrationSetting.key_hash == hashlib.sha256(key.encode()).hexdigest(), IntegrationSetting.kind == "api_key",
                    IntegrationSetting.enabled.is_(True)).first())
    org = db.get(Company, item.tenant_id) if item else None
    if not item or not org:
        raise HTTPException(status_code=401, detail="Invalid or revoked API key.")
    path = request.url.path if request else ""
    path = path[3:] if path.startswith("/v1/") else path
    if not request or request.method not in ("GET", "HEAD") or not any(path == p or path.startswith(p + "/") for p in API_KEY_PATHS):
        raise HTTPException(status_code=403, detail="API keys are read-only and limited to: " + ", ".join(API_KEY_PATHS) + ".")
    now = datetime.now(timezone.utc)
    last = item.last_triggered_at
    if last is None or (now - (last if last.tzinfo else last.replace(tzinfo=timezone.utc))).total_seconds() > 60:
        item.last_triggered_at = now  # "last used", written at most once a minute
        db.commit()
    role = org.role if org.role in ("exporter", "importer", "distributor") else "exporter"  # never admin
    return ActorContext(user_id=f"api_key:{item.id}", org_id=item.tenant_id, role=role, auth_method="api_key")


def get_actor_context(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_org_id: str | None = Header(default=None),
    x_role: str | None = Header(default=None),
    db: Session = Depends(get_db),
    request: Request = None,  # type: ignore[assignment]  # FastAPI injects it; direct callers may omit it
) -> ActorContext:
    """Resolve actor context from a session token, an organization API key, or gated demo headers."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token.startswith(API_KEY_PREFIX):
            return _actor_from_api_key(token, request, db)
        claims = decode_and_verify_bearer_token(token)
        if "tv" in claims:
            # Account tokens are revocable: logout / password change bump token_version and
            # deactivated users lose access immediately.
            user = db.query(OrganizationUser).filter(OrganizationUser.id == str(claims.get("sub"))).first()
            if not user or not user.is_active or int(claims["tv"]) != int(user.token_version or 0):
                raise HTTPException(status_code=401, detail="Session is no longer valid. Please sign in again.")
        return ActorContext(
            user_id=str(claims.get("sub") or "oidc_user"),
            org_id=str(claims.get("org_id") or ""),
            role=str(claims.get("role") or "exporter").lower(),
            auth_method="jwt_bearer",
            auth_time=int(claims["auth_time"]) if claims.get("auth_time") else None,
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


def get_optional_actor(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_org_id: str | None = Header(default=None),
    x_role: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> ActorContext | None:
    """The signed-in actor, or None on public endpoints that show more to members."""
    try:
        return get_actor_context(authorization, x_user_id, x_org_id, x_role, db)
    except HTTPException:
        return None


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


HEAVY_PREFIXES = ("/opportunities", "/reports", "/tariffs/compare", "/landed-cost", "/advisor/ask", "/trade/outlook",
                  "/routes/options", "/exports", "/ingestion", "/alerts/evaluate")


class InMemoryRateLimiter:
    """Sliding-window per-IP limiter with a tighter budget for expensive endpoints.

    `check` returns None when allowed, else the seconds to wait. In process memory: with several workers each keeps its
    own count, so put a shared limiter in front when scaling out (see README).
    """

    def __init__(self, max_per_minute: int = 180, heavy_per_minute: int = 30) -> None:
        self.max_per_minute = max_per_minute
        self.heavy_per_minute = heavy_per_minute
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._calls = 0

    @staticmethod
    def is_heavy(path: str) -> bool:
        p = path[3:] if path.startswith("/v1/") or path == "/v1" else path
        return any(p == h or p.startswith(h + "/") or p.startswith(h + "?") for h in HEAVY_PREFIXES)

    def check(self, request: Request) -> int | None:
        if request.method == "OPTIONS":
            return None
        ip = LoginThrottle.client_ip(request)
        from app.services.cache_service import cache_service

        window = int(time.time() // 60)
        shared_used = False
        for key, limit in ((ip, self.max_per_minute), (f"{ip}|heavy", self.heavy_per_minute)):
            if key.endswith("|heavy") and not self.is_heavy(request.url.path):
                continue
            count = cache_service.incr_counter(f"rl:{key}:{window}", 70)
            if count is None:
                break  # no shared store: use the in-process window below
            shared_used = True
            if count > limit:
                return 60 - int(time.time() % 60) + 1
        if shared_used:
            return None
        now = time.monotonic()
        cutoff = now - 60.0
        for key, limit in ((ip, self.max_per_minute), (f"{ip}|heavy", self.heavy_per_minute)):
            if key.endswith("|heavy") and not self.is_heavy(request.url.path):
                continue
            recent = [t for t in self._hits[key] if t >= cutoff]
            if len(recent) >= limit:
                self._hits[key] = recent
                return max(1, int(60 - (now - recent[0])) + 1)
            recent.append(now)
            self._hits[key] = recent
        self._calls += 1
        if self._calls % 500 == 0:  # drop idle addresses so memory stays bounded under address churn
            self._hits = defaultdict(list, {k: v for k, v in self._hits.items() if v and v[-1] >= cutoff})
        return None


class LoginThrottle:
    """Failed-login lockout to slow credential stuffing / brute force.

    Two counters: per (email, client IP) and per email alone (so rotating IPs cannot bypass it).
    State is in process memory; run a single worker or front the API with a shared rate limiter
    (see README) when scaling out. Client IP honours X-Forwarded-For only when
    TRADEBRIDGE_TRUST_PROXY_HEADERS=1, otherwise every user behind a proxy would share one IP.
    """

    def __init__(self, max_failures: int = 5, max_failures_per_email: int = 20, window_sec: int = 900) -> None:
        self.max_failures = max_failures
        self.max_failures_per_email = max_failures_per_email
        self.window_sec = window_sec
        self._failures: dict[str, list[float]] = defaultdict(list)

    @staticmethod
    def client_ip(request: Request) -> str:
        if settings.trust_proxy_headers:
            fwd = request.headers.get("x-forwarded-for", "")
            if fwd:
                return fwd.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def _keys(self, email: str, request: Request) -> tuple[str, str]:
        e = email.strip().lower()
        return f"{e}|{self.client_ip(request)}", f"{e}|*"

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self.window_sec
        self._failures[key] = [t for t in self._failures[key] if t >= cutoff]
        return self._failures[key]

    def check(self, email: str, request: Request) -> None:
        from app.services.cache_service import cache_service

        k_ip, k_all = self._keys(email, request)
        shared_ip, shared_all = cache_service.get_counter(f"lf:{k_ip}"), cache_service.get_counter(f"lf:{k_all}")
        if shared_ip is not None and shared_all is not None:
            if shared_ip >= self.max_failures or shared_all >= self.max_failures_per_email:
                raise HTTPException(status_code=429, detail="Too many failed sign-in attempts. Try again later.")
            return
        if len(self._recent(k_ip)) >= self.max_failures or len(self._recent(k_all)) >= self.max_failures_per_email:
            raise HTTPException(status_code=429, detail="Too many failed sign-in attempts. Try again later.")

    def record_failure(self, email: str, request: Request) -> None:
        from app.services.cache_service import cache_service

        now = time.monotonic()
        for k in self._keys(email, request):
            self._failures[k].append(now)
            cache_service.incr_counter(f"lf:{k}", self.window_sec)

    def reset(self, email: str, request: Request) -> None:
        from app.services.cache_service import cache_service

        self._failures.pop(self._keys(email, request)[0], None)
        cache_service.delete_key(f"lf:{self._keys(email, request)[0]}")


login_throttle = LoginThrottle()


def _link_key() -> bytes:
    return (settings.link_secret or settings.jwt_secret).encode()


def _purpose_signature(purpose: str, user: OrganizationUser, exp: int) -> str:
    # Binds the token to the current password hash + token_version so it is single-use.
    msg = f"{purpose}|{user.id}|{exp}|{user.password_hash[-16:]}|{user.token_version}".encode()
    return hmac.new(_link_key(), msg, hashlib.sha256).hexdigest()


def make_purpose_token(purpose: str, user: OrganizationUser, ttl_sec: int) -> str:
    exp = int(time.time()) + ttl_sec
    return f"{user.id}.{exp}.{_purpose_signature(purpose, user, exp)}"


def verify_purpose_token(purpose: str, token: str, db: Session) -> OrganizationUser:
    try:
        uid, exp_s, sig = token.split(".")
        exp = int(exp_s)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid or expired link.") from exc
    user = db.query(OrganizationUser).filter(OrganizationUser.id == uid).first()
    if not user or exp < int(time.time()) or not hmac.compare_digest(sig, _purpose_signature(purpose, user, exp)):
        raise HTTPException(status_code=400, detail="Invalid or expired link.")
    return user


def make_invite_token(org_id: str, email: str, ttl_sec: int = 7 * 86400) -> str:
    """Stateless signed invitation. Single-use because the invited email can only register once."""
    import base64

    exp = int(time.time()) + ttl_sec
    payload = f"{org_id}|{email.strip().lower()}|{exp}"
    sig = hmac.new(_link_key(), f"invite|{payload}".encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}|{sig}".encode()).decode()


def read_invite_token(token: str) -> tuple[str, str]:
    import base64

    bad = HTTPException(status_code=400, detail="This invitation is invalid or has expired.")
    try:
        org_id, email, exp_s, sig = base64.urlsafe_b64decode(token.encode()).decode().split("|")
        exp = int(exp_s)
    except Exception as exc:
        raise bad from exc
    good = hmac.new(_link_key(), f"invite|{org_id}|{email}|{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, good) or exp < time.time():
        raise bad
    return org_id, email


def send_email(to: str, subject: str, body: str, attachments: list[tuple[str, bytes]] | None = None) -> bool:
    """Send via Resend when RESEND_API_KEY is configured; otherwise log (dev) and report False."""
    import logging

    key = os.environ.get("RESEND_API_KEY")
    if not key:
        log = logging.getLogger("tradebridge.mail")
        if settings.auth_mode == "jwt_strict":
            log.error("Email NOT sent: RESEND_API_KEY is not configured (to=%s subject=%s)", to, subject)
        else:  # local dev only: surface the link so flows can be exercised without a mail provider
            log.warning("Email not sent (no RESEND_API_KEY). To=%s Subject=%s\n%s", to, subject, body)
        return False
    import httpx

    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {key}"},
        json={"from": os.environ.get("TRADEBRIDGE_MAIL_FROM", "TradeBridge <no-reply@tradebridge.local>"), "to": [to], "subject": subject, "text": body,
              **({"attachments": [{"filename": n, "content": base64.b64encode(d).decode()} for n, d in attachments]} if attachments else {})},
        timeout=10,
    )
    return resp.status_code < 300
