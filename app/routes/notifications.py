from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Notification
from app.services import notifications as notification_service

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@notifications_bp.get("/")
@login_required
def index():
    return render_template(
        "notifications/index.html",
        items=notification_service.recent(current_user.id),
        layout=f"layouts/{current_user.role}.html",
    )


@notifications_bp.post("/read-all")
@login_required
def read_all():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {"is_read": True}
    )
    db.session.commit()
    return redirect(url_for("notifications.index"))


@notifications_bp.post("/<int:notification_id>/read")
@login_required
def read_one(notification_id):
    notification = Notification.query.filter_by(
        id=notification_id, user_id=current_user.id
    ).first_or_404()
    notification.is_read = True
    db.session.commit()
    return redirect(notification.link or url_for("notifications.index"))
