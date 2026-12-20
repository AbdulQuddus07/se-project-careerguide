import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user

from app.constants import ROLE_EMPLOYER, ROLE_STUDENT
from app.extensions import db, limiter
from app.forms.auth import (
    EmployerRegisterForm,
    ForgotPasswordForm,
    LoginForm,
    ResetPasswordForm,
    StudentRegisterForm,
)
from app.models import EmployerProfile, PasswordResetToken, StudentProfile, User
from app.utils.time import utc_now

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def safe_next_url(target: str | None) -> str | None:
    """Allow only same-site paths as the post-login destination (prevents open redirects)."""
    if not target:
        return None
    parsed = urlparse(target)
    if (
        parsed.scheme
        or parsed.netloc
        or not target.startswith("/")
        or target.startswith("//")
    ):
        return None
    return target


def hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def _naive_utc_now():
    """Database DateTime columns are timezone-naive UTC, so compare against naive UTC."""
    return utc_now().replace(tzinfo=None)


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard_redirect"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        # One message for unknown email and wrong password (no user enumeration).
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        elif not user.is_active:
            flash(
                "This account has been deactivated. Please contact the administrator.",
                "danger",
            )
        else:
            session.clear()  # fresh session at login (prevents session fixation)
            login_user(user)
            session.permanent = True
            flash(f"Welcome back, {user.name}!", "success")
            return redirect(
                safe_next_url(request.args.get("next"))
                or url_for("main.dashboard_redirect")
            )
    return render_template("auth/login.html", form=form)


@auth_bp.route("/register/student", methods=["GET", "POST"])
def register_student():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard_redirect"))
    form = StudentRegisterForm()
    if form.validate_on_submit():
        user = User(
            name=form.name.data.strip(),
            email=form.email.data.strip().lower(),
            role=ROLE_STUDENT,
            is_verified=True,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()
        db.session.add(StudentProfile(user_id=user.id))
        db.session.commit()
        flash("Account created. You can log in now.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register_student.html", form=form)


@auth_bp.route("/register/employer", methods=["GET", "POST"])
def register_employer():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard_redirect"))
    form = EmployerRegisterForm()
    if form.validate_on_submit():
        user = User(
            name=form.name.data.strip(),
            email=form.email.data.strip().lower(),
            role=ROLE_EMPLOYER,
            is_verified=False,
        )  # an administrator verifies employers
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()
        db.session.add(
            EmployerProfile(
                user_id=user.id, company_name=form.company_name.data.strip()
            )
        )
        db.session.commit()
        flash(
            "Employer account created. An administrator must verify it before you can post jobs.",
            "success",
        )
        return redirect(url_for("auth.login"))
    return render_template("auth/register_employer.html", form=form)


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/forgot", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot_password():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        dev_link = None
        if user and user.is_active:
            raw_token = secrets.token_urlsafe(32)
            db.session.add(
                PasswordResetToken(
                    user_id=user.id,
                    token_hash=hash_reset_token(
                        raw_token
                    ),  # the raw token is never stored
                    expires_at=_naive_utc_now()
                    + timedelta(minutes=current_app.config["RESET_TOKEN_MINUTES"]),
                )
            )
            db.session.commit()
            dev_link = url_for("auth.reset_password", token=raw_token, _external=True)
            from app.services import mailer

            mailer.send_email(
                user.email,
                "CareerGuide Password Reset",
                f"Hello {user.name},\n\nUse the link below to reset your CareerGuide password:\n{dev_link}\n\n"
                f"This link expires in {current_app.config['RESET_TOKEN_MINUTES']} minutes.",
            )
        # Same public message whether or not the email exists.
        flash("If that email is registered, a reset link has been created.", "info")
        if dev_link and current_app.config["DEV_SHOW_RESET_LINK"]:
            return render_template(
                "auth/forgot.html", form=ForgotPasswordForm(), dev_link=dev_link
            )
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html", form=form, dev_link=None)


@auth_bp.route("/reset/<token>", methods=["GET", "POST"])
def reset_password(token):
    record = PasswordResetToken.query.filter_by(
        token_hash=hash_reset_token(token), used_at=None
    ).first()
    if record is None or record.expires_at < _naive_utc_now():
        flash("This reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))
    form = ResetPasswordForm()
    if form.validate_on_submit():
        user = db.session.get(User, record.user_id)
        user.set_password(form.password.data)
        record.used_at = _naive_utc_now()  # single use
        db.session.commit()
        flash("Password updated. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset.html", form=form)
