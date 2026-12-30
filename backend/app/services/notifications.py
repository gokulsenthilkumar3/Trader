"""In-app notices for organizations, mirrored to their webhooks."""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.db.models import Notification
from app.services.webhook_service import queue_webhook_event


def notify(db: Session, org_id: str | None, kind: str, title: str, body: str = "", link: str = "") -> None:
    """Queue an in-app notice and a `tradebridge.<kind>` webhook event. Both commit with the caller's change."""
    if org_id:
        db.add(Notification(id=f"ntf_{uuid.uuid4().hex[:10]}", org_id=org_id, kind=kind, title=title[:200], body=body[:600], link=link[:200]))
        queue_webhook_event(db, org_id, f"tradebridge.{kind}", {"title": title, "body": body})
