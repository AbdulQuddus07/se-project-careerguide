"""In-app notifications. Callers commit the session (so a notification and the action that caused it save together)."""

from app.extensions import db
from app.models import Notification


def notify(
    user_id: int, title: str, message: str, link: str | None = None
) -> Notification:
    if link and (not link.startswith("/") or link.startswith("//")):
        link = None  # only links inside this site are stored
    notification = Notification(
        user_id=user_id, title=title[:150], message=message, link=link
    )
    db.session.add(notification)
    return notification


def unread_count(user_id: int) -> int:
    return Notification.query.filter_by(user_id=user_id, is_read=False).count()


def recent(user_id: int, limit: int = 50) -> list[Notification]:
    return (
        Notification.query.filter_by(user_id=user_id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .all()
    )
