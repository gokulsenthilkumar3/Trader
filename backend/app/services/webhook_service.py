import hashlib
import hmac
import ipaddress
import json
import socket
import time
import uuid
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import IntegrationSetting, WebhookDelivery


def validate_webhook_target_url(target_url: str) -> tuple[bool, str]:
    """Validate webhook URL scheme and block SSRF into private, loopback, or metadata networks."""
    url = (target_url or "").strip()
    if not url:
        return True, "no_target_dry_run"
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False, "Only http:// or https:// URLs with valid hostnames are permitted."

    host = parsed.hostname.lower()
    if not settings.allow_local_webhook_targets:
        if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}:
            return False, f"SSRF protection blocked internal host '{host}'."
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
            for info in infos:
                ip_str = info[4][0].split("%")[0]
                ip_obj = ipaddress.ip_address(ip_str)
                if (
                    not ip_obj.is_global  # also covers shared address space (100.64.0.0/10), where some clouds keep instance metadata
                    or ip_obj.is_private
                    or ip_obj.is_loopback
                    or ip_obj.is_link_local
                    or ip_obj.is_reserved
                    or ip_obj.is_multicast
                ):
                    return False, f"SSRF protection blocked private/reserved address {ip_str}."
        except socket.gaierror:
            # Allow test domains in offline mode when unresolvable only if hostname isn't literal IP
            try:
                ip_obj = ipaddress.ip_address(host)
                if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                    return False, f"SSRF protection blocked private address {host}."
            except ValueError:
                pass
    return True, "ok"


def sign_webhook_payload(secret_key: str, timestamp: int, body_bytes: bytes) -> str:
    """Compute Stripe-style HMAC-SHA256 webhook signature header."""
    signed_content = f"{timestamp}.".encode("utf-8") + body_bytes
    sig = hmac.new(secret_key.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={sig}"


async def dispatch_webhook_event(
    db: Session,
    *,
    tenant_id: str,
    event_type: str,
    payload: dict,
    integration_id: str | None = None,
) -> list[dict]:
    """Sign and dispatch event payloads to tenant webhooks (recording immutable WebhookDelivery audit logs)."""
    q = db.query(IntegrationSetting).filter(
        IntegrationSetting.tenant_id == tenant_id,
        IntegrationSetting.enabled.is_(True),
    )
    if integration_id:
        q = q.filter(IntegrationSetting.id == integration_id)
    else:
        q = q.filter(IntegrationSetting.kind == "webhook")

    targets = q.all()
    results: list[dict] = []
    now_ts = int(time.time())
    envelope = {
        "event": event_type,
        "tenant_id": tenant_id,
        "timestamp": now_ts,
        "data": payload,
    }
    raw_bytes = json.dumps(envelope, separators=(",", ":"), default=str).encode("utf-8")

    for hook in targets:
        signing_secret = str((hook.config_json or {}).get("token_hash") or hook.secret_prefix or settings.jwt_secret)
        sig_header = sign_webhook_payload(signing_secret, now_ts, raw_bytes)
        ok_url, reason = validate_webhook_target_url(hook.target)

        delivery_status = "dry_run"
        http_status = 0
        snippet = reason

        if not ok_url:
            delivery_status = "blocked_ssrf"
        elif hook.target.strip():
            if settings.enable_live_external_fetch:
                try:
                    async with httpx.AsyncClient(timeout=4.0) as client:
                        resp = await client.post(
                            hook.target.strip(),
                            content=raw_bytes,
                            headers={
                                "Content-Type": "application/json",
                                "X-TradeBridge-Event": event_type,
                                "X-TradeBridge-Signature": sig_header,
                            },
                        )
                        http_status = resp.status_code
                        delivery_status = "delivered" if 200 <= resp.status_code < 300 else "failed"
                        snippet = resp.text[:250]
                except Exception as exc:
                    delivery_status = "failed"
                    snippet = str(exc)[:250]
            else:
                delivery_status = "dry_run"
                snippet = "External delivery disabled in test/offline mode"

        rec = WebhookDelivery(
            id=f"whd_{uuid.uuid4().hex[:10]}",
            integration_id=hook.id,
            tenant_id=tenant_id,
            event_type=event_type,
            target_url=hook.target or "(dry-run)",
            payload_json=envelope,
            signature_header=sig_header,
            delivery_status=delivery_status,
            http_status=http_status,
            response_snippet=snippet[:280],
        )
        db.add(rec)
        results.append(
            {
                "id": rec.id,
                "integration_id": hook.id,
                "event_type": event_type,
                "delivery_status": delivery_status,
                "http_status": http_status,
                "signature_header": sig_header,
                "snippet": snippet,
            }
        )

    return results
