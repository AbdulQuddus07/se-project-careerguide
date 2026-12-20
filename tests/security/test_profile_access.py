import io
from pathlib import Path

import pytest

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import Education, StudentProfile, StudentSkill, User

PROTECTED = [
    ("get", "/student/profile"),
    ("post", "/student/profile"),
    ("post", "/student/profile/education"),
    ("post", "/student/profile/education/1/delete"),
    ("post", "/student/profile/photo"),
    ("post", "/student/profile/photo/delete"),
    ("get", "/student/profile/photo"),
    ("get", "/student/skills"),
    ("post", "/student/skills"),
    ("post", "/student/skills/1/delete"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_anonymous_users_are_sent_to_login(client, method, path):
    response = getattr(client, method)(path)

    assert response.status_code == 302 and "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("role", ["employer", "admin"])
@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_other_roles_get_403(client, login, make_user, role, method, path):
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    assert getattr(client, method)(path).status_code == 403


@pytest.mark.parametrize(
    "path",
    [
        "/student/profile/education/1/delete",
        "/student/skills/1/delete",
        "/student/profile/photo/delete",
    ],
)
def test_destructive_routes_do_not_accept_get(client, login, make_user, path):
    make_user("s@example.com")
    login("s@example.com")

    assert client.get(path).status_code == 405


def test_students_cannot_delete_each_others_records(
    client, login, make_user, make_skills
):
    skills = make_skills()
    owner_id = make_user("owner@example.com")
    owner_profile = StudentProfile.query.filter_by(user_id=owner_id).one()
    education = Education(
        student_profile_id=owner_profile.id, institution="Uni", degree="BS"
    )
    skill = StudentSkill(
        student_profile_id=owner_profile.id, skill_id=skills["Python"], proficiency=3
    )
    db.session.add_all([education, skill])
    db.session.commit()
    education_id, skill_id = education.id, skill.id

    make_user("attacker@example.com")
    login("attacker@example.com")

    assert (
        client.post(f"/student/profile/education/{education_id}/delete").status_code
        == 404
    )
    assert client.post(f"/student/skills/{skill_id}/delete").status_code == 404
    assert db.session.get(Education, education_id) is not None
    assert db.session.get(StudentSkill, skill_id) is not None


def test_photo_route_only_ever_serves_the_callers_own_photo(
    client, login, make_user, image_bytes
):
    make_user("a@example.com")
    login("a@example.com")
    client.post(
        "/student/profile/photo",
        data={"photo": (io.BytesIO(image_bytes()), "a.png")},
        content_type="multipart/form-data",
    )
    assert client.get("/student/profile/photo").status_code == 200
    client.post("/auth/logout")

    make_user("b@example.com")
    login("b@example.com")
    assert (
        client.get("/student/profile/photo").status_code == 404
    )  # B has no photo, A's is not exposed


HOSTILE_UPLOADS = [
    ("shell.php", b"<?php system($_GET['c']); ?>"),
    ("fake.png", b"<?php system($_GET['c']); ?>"),
    ("fake.jpg", b"This is not an image at all"),
    (
        "vector.svg",
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    ),
    ("empty.png", b""),
    ("page.html", b"<html><script>alert(1)</script></html>"),
    ("archive.png.exe", b"MZ\x90\x00"),
]


@pytest.mark.parametrize(("name", "payload"), HOSTILE_UPLOADS)
def test_hostile_uploads_are_rejected_and_nothing_is_stored(
    client, login, make_user, app, name, payload
):
    make_user("up@example.com")
    login("up@example.com")
    response = client.post(
        "/student/profile/photo",
        data={"photo": (io.BytesIO(payload), name)},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert StudentProfile.query.filter_by(user_id=1).one().photo_path is None
    assert list(Path(app.config["UPLOAD_FOLDER"]).rglob("*.*")) == []


def test_oversized_request_is_refused(client, login, make_user):
    make_user("big@example.com")
    login("big@example.com")
    response = client.post(
        "/student/profile/photo",
        data={"photo": (io.BytesIO(b"0" * (6 * 1024 * 1024)), "huge.png")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 413


def test_uploads_are_not_inside_the_public_static_folder(app):
    upload_root = Path(TestingConfig.UPLOAD_FOLDER).resolve()
    static_root = Path(app.static_folder).resolve()

    assert static_root not in upload_root.parents and upload_root != static_root


def test_profile_changes_need_a_csrf_token():
    class CsrfOn(TestingConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfOn)
    with app.app_context():
        db.create_all()
        user = User(
            name="Csrf User", email="csrf@example.com", role="student", is_verified=True
        )
        user.set_password("Passw0rd123")
        db.session.add(user)
        db.session.flush()
        db.session.add(StudentProfile(user_id=user.id))
        db.session.commit()
        client = app.test_client()
        with client.session_transaction() as session:  # a genuinely logged-in session
            session["_user_id"] = str(user.id)
            session["_fresh"] = True
        assert client.get("/student/profile").status_code == 200
        assert (
            client.post("/student/profile", data={"name": "Changed Name"}).status_code
            == 400
        )
        assert (
            client.post(
                "/student/skills", data={"skill_id": "1", "proficiency": "3"}
            ).status_code
            == 400
        )
        db.session.expire_all()
        assert db.session.get(User, user.id).name == "Csrf User"
        db.session.remove()
        db.drop_all()
