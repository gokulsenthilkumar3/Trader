"""In-app notices for organizations."""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.db.models import Notification


def notify(db: Session, org_id: str | None, kind: str, title: str, body: str = "", link: str = "") -> None:
    """Queue an in-app notice for an organization. Added to the caller's transaction, so it commits with the change."""
    if org_id:
        db.add(Notification(id=f"ntf_{uuid.uuid4().hex[:10]}", org_id=org_id, kind=kind, title=title[:200], body=body[:600], link=link[:200]))
