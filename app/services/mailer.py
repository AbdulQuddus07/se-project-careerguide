"""Lightweight SMTP email sender using configured MAIL_* environment variables."""

import os
import smtplib
from email.message import EmailMessage


def is_configured() -> bool:
    return bool(
        os.environ.get("MAIL_SERVER", "").strip()
        and os.environ.get("MAIL_USERNAME", "").strip()
        and os.environ.get("MAIL_PASSWORD", "").strip()
    )


def send_email(to_email: str, subject: str, body: str) -> bool:
    """Send a plain-text email via SMTP. Returns True on success, False otherwise."""
    if not is_configured() or not to_email:
        return False

    server_host = os.environ.get("MAIL_SERVER", "").strip()
    port = int(os.environ.get("MAIL_PORT", "587") or 587)
    username = os.environ.get("MAIL_USERNAME", "").strip()
    password = os.environ.get("MAIL_PASSWORD", "").strip()
    use_tls = os.environ.get("MAIL_USE_TLS", "true").lower() in {"1", "true", "yes"}

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = username
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(server_host, port, timeout=10) as smtp:
            if use_tls:
                smtp.starttls()
            smtp.login(username, password)
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError):
        return False
