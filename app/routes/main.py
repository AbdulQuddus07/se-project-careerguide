from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user


main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    """Render the public landing page."""
    return render_template("public/index.html")


@main_bp.get("/dashboard")
def dashboard_redirect():
    """Send a logged-in user to the workspace for their role."""
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login"))
    return redirect(url_for(f"{current_user.role}.dashboard"))
