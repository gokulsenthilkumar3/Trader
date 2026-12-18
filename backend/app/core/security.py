from collections import defaultdict
from datetime import datetime, timezone
import time
import uuid

from fastapi import Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.models import AuditLog


class ActorContext(BaseModel):
    """OIDC-compatible organization & role context extracted per request."""

    user_id: str = "demo_user"
    org_id: str = "comp_in_kovai_motors"
    role: str = "exporter"  # exporter | importer | analyst | admin


def get_actor_context(
    x_user_id: str | None = Header(default=None),
    x_org_id: str | None = Header(default=None),
    x_role: str | None = Header(default=None),
) -> ActorContext:
    """Resolve actor context from gateway/OIDC-forwarded headers (or local demo defaults)."""
    return ActorContext(
        user_id=x_user_id or "demo_user",
        org_id=x_org_id or "comp_in_kovai_motors",
        role=(x_role or "exporter").lower(),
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
