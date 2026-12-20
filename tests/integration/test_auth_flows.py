import re
from datetime import timedelta

from app.extensions import db
from app.models import EmployerProfile, PasswordResetToken, StudentProfile, User
from app.utils.time import utc_now

GOOD = "Passw0rd123"


def _register_student(client, email="new@example.com", password=GOOD):
    return client.post(
        "/auth/register/student",
        data={
            "name": "New Student",
            "email": email,
            "password": password,
            "confirm": password,
        },
    )


def test_student_registration_creates_user_and_profile(client, app):
    response = _register_student(client)

    assert response.status_code == 302
    user = User.query.filter_by(email="new@example.com").one()
    assert user.role == "student" and user.is_verified is True
    assert user.password_hash != GOOD and user.check_password(GOOD)
    assert StudentProfile.query.filter_by(user_id=user.id).count() == 1


def test_registration_email_is_normalised_and_unique(client, app):
    _register_student(client, email="Mixed@Example.com")
    response = _register_student(client, email="MIXED@example.com")

    assert response.status_code == 200
    assert b"already registered" in response.data
    assert User.query.filter_by(email="mixed@example.com").count() == 1


def test_weak_or_mismatched_passwords_are_rejected(client, app):
    for index, bad in enumerate(("short1", "onlyletters", "12345678")):
        response = _register_student(
            client, email=f"weak{index}@example.com", password=bad
        )
        assert response.status_code == 200
        assert User.query.filter_by(email=f"weak{index}@example.com").count() == 0
    response = client.post(
        "/auth/register/student",
        data={
            "name": "A B",
            "email": "mm@example.com",
            "password": GOOD,
            "confirm": "Different123",
        },
    )
    assert response.status_code == 200 and b"do not match" in response.data


def test_employer_registration_starts_unverified(client, app):
    response = client.post(
        "/auth/register/employer",
        data={
            "company_name": "Acme Ltd",
            "name": "Boss",
            "email": "boss@acme.com",
            "password": GOOD,
            "confirm": GOOD,
        },
    )

    assert response.status_code == 302
    user = User.query.filter_by(email="boss@acme.com").one()
    assert user.role == "employer" and user.is_verified is False
    assert (
        EmployerProfile.query.filter_by(user_id=user.id).one().company_name
        == "Acme Ltd"
    )


def test_login_sends_each_role_to_its_dashboard(client, login, make_user):
    for role in ("student", "employer", "admin"):
        make_user(f"{role}@example.com", role=role)
    for role in ("student", "employer", "admin"):
        client.post("/auth/logout")
        response = login(f"{role}@example.com")
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/dashboard")
        assert client.get(f"/{role}/dashboard").status_code == 200


def test_failed_logins_use_the_same_message(client, login, make_user):
    make_user("real@example.com")
    wrong_password = login("real@example.com", "WrongPass123")
    unknown_email = login("ghost@example.com", "WrongPass123")

    assert wrong_password.status_code == 200 and unknown_email.status_code == 200
    assert b"Invalid email or password." in wrong_password.data
    assert b"Invalid email or password." in unknown_email.data


def test_deactivated_account_cannot_log_in(client, login, make_user):
    make_user("off@example.com", active=False)
    response = login("off@example.com")

    assert response.status_code == 200 and b"deactivated" in response.data
    assert client.get("/student/dashboard").status_code == 302


def test_logout_requires_post_and_ends_the_session(client, login, make_user):
    make_user("out@example.com")
    login("out@example.com")

    assert client.get("/auth/logout").status_code == 405
    client.post("/auth/logout")
    assert client.get("/student/dashboard").status_code == 302


def test_login_next_parameter_only_allows_local_paths(client, login, make_user):
    make_user("nx@example.com")
    for evil in (
        "https://evil.example.com",
        "//evil.example.com",
        "javascript:alert(1)",
    ):
        client.post("/auth/logout")
        response = client.post(
            f"/auth/login?next={evil}",
            data={"email": "nx@example.com", "password": GOOD},
        )
        assert "evil.example.com" not in response.headers["Location"]
        assert "javascript" not in response.headers["Location"]
    client.post("/auth/logout")
    response = client.post(
        "/auth/login?next=/student/dashboard",
        data={"email": "nx@example.com", "password": GOOD},
    )
    assert response.headers["Location"].endswith("/student/dashboard")


def test_password_reset_works_once(client, make_user):
    make_user("reset@example.com")
    response = client.post("/auth/forgot", data={"email": "reset@example.com"})
    link = re.search(rb"/auth/reset/[\w\-]+", response.data).group(0).decode()

    record = PasswordResetToken.query.one()
    assert link.split("/")[-1] not in record.token_hash  # only a hash is stored
    assert client.get(link).status_code == 200
    done = client.post(link, data={"password": "BrandNew123", "confirm": "BrandNew123"})
    assert done.status_code == 302
    assert (
        User.query.filter_by(email="reset@example.com")
        .one()
        .check_password("BrandNew123")
    )
    assert client.get(link).status_code == 302  # second use is refused


def test_reset_for_unknown_email_creates_nothing(client, app):
    response = client.post("/auth/forgot", data={"email": "ghost@example.com"})

    assert response.status_code == 302
    assert PasswordResetToken.query.count() == 0


def test_expired_reset_link_is_rejected(client, make_user):
    make_user("late@example.com")
    response = client.post("/auth/forgot", data={"email": "late@example.com"})
    link = re.search(rb"/auth/reset/[\w\-]+", response.data).group(0).decode()
    record = PasswordResetToken.query.one()
    record.expires_at = utc_now().replace(tzinfo=None) - timedelta(minutes=1)
    db.session.commit()

    assert client.get(link).status_code == 302


def test_navigation_shows_login_for_visitors_and_workspace_for_members(
    client, login, make_user
):
    assert b"Log in" in client.get("/").data
    make_user("nav@example.com")
    login("nav@example.com")
    assert b"My workspace" in client.get("/").data
