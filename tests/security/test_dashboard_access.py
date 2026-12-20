import pytest

from app import create_app
from app.config import TestingConfig
from app.extensions import db, limiter

DASHBOARDS = {
    "student": "/student/dashboard",
    "employer": "/employer/dashboard",
    "admin": "/admin/dashboard",
}


@pytest.mark.parametrize("path", DASHBOARDS.values())
def test_anonymous_visitors_are_sent_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("role", DASHBOARDS)
def test_each_role_is_blocked_from_other_dashboards(client, login, make_user, role):
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    for other_role, path in DASHBOARDS.items():
        expected = 200 if other_role == role else 403
        assert client.get(path).status_code == expected, (role, path)


def test_forbidden_page_is_custom(client, login, make_user):
    make_user("s@example.com")
    login("s@example.com")
    response = client.get("/admin/dashboard")

    assert response.status_code == 403
    assert b"do not have access" in response.data


def test_dashboard_redirect_uses_role(client, login, make_user):
    make_user("a@example.com", role="admin")
    login("a@example.com")

    assert client.get("/dashboard").headers["Location"].endswith("/admin/dashboard")


def test_admin_dashboard_counts_are_real(client, login, make_user):
    make_user("admin@example.com", role="admin")
    make_user("s1@example.com")
    make_user("s2@example.com")
    make_user("e1@example.com", role="employer", verified=False)
    login("admin@example.com")
    page = client.get("/admin/dashboard").data.decode()

    import re

    values = re.findall(r'stat-value">(\d+)<', page)
    assert values[:3] == ["2", "1", "1"]  # students, employers, awaiting verification


def test_posts_without_csrf_token_are_rejected():
    class CsrfOn(TestingConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfOn)
    with app.app_context():
        db.create_all()
        response = app.test_client().post(
            "/auth/login", data={"email": "a@example.com", "password": "x"}
        )
        assert response.status_code == 400
        db.session.remove()
        db.drop_all()


def test_login_is_rate_limited():
    class LimitOn(TestingConfig):
        RATELIMIT_ENABLED = True

    app = create_app(LimitOn)
    with app.app_context():
        db.create_all()
        client = app.test_client()
        codes = [
            client.post(
                "/auth/login", data={"email": "x@example.com", "password": "bad"}
            ).status_code
            for _ in range(12)
        ]
        limiter.reset()
        db.session.remove()
        db.drop_all()
    assert codes[0] == 200 and codes[-1] == 429


def test_security_headers_cookie_flags_and_xss_escaping(client):
    app_cookie = client.application.config
    assert app_cookie["SESSION_COOKIE_HTTPONLY"] is True
    assert app_cookie["SESSION_COOKIE_SAMESITE"] == "Lax"
    response = client.post(
        "/auth/login", data={"email": "<script>alert(1)</script>", "password": "x"}
    )
    assert b"<script>alert(1)</script>" not in response.data
