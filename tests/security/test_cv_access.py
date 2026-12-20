import pytest

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import Resume, ResumeProject, StudentProfile, User

PAGES = ["/student/cv/", "/student/cv/preview", "/student/cv/download"]
POST_ROUTES = [
    "/student/cv/summary",
    "/student/cv/education/add",
    "/student/cv/experience/add",
    "/student/cv/projects/add",
    "/student/cv/certifications/add",
    "/student/cv/education/import",
    "/student/cv/projects/1/delete",
]


@pytest.mark.parametrize("path", PAGES)
def test_anonymous_visitors_are_sent_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 302 and "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("path", POST_ROUTES)
def test_anonymous_posts_are_sent_to_login(client, path):
    response = client.post(path, data={"name": "x"})

    assert response.status_code == 302 and "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("role", ["employer", "admin"])
def test_other_roles_are_forbidden(client, login, make_user, role):
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    for path in PAGES:
        assert client.get(path).status_code == 403, path
    for path in POST_ROUTES:
        assert client.post(path, data={"name": "x"}).status_code == 403, path
    assert Resume.query.count() == 0


@pytest.mark.parametrize(
    "path",
    [
        "/student/cv/projects/1/delete",
        "/student/cv/education/import",
        "/student/cv/summary",
        "/student/cv/projects/add",
    ],
)
def test_state_changing_routes_refuse_get(client, login, make_user, path):
    make_user("s@example.com")
    login("s@example.com")

    assert client.get(path).status_code == 405


def test_unknown_sections_do_not_exist(client, login, make_user):
    make_user("s@example.com")
    login("s@example.com")

    for path in (
        "/student/cv/hackers/add",
        "/student/cv/users/1/delete",
        "/student/cv/..%2fadmin/add",
    ):
        assert client.post(path, data={"name": "x"}).status_code == 404, path


def test_students_cannot_delete_each_others_entries(client, login, make_user):
    make_user("owner@example.com")
    login("owner@example.com")
    client.post("/student/cv/projects/add", data={"name": "Owner's project"})
    item_id = ResumeProject.query.one().id
    client.post("/auth/logout")
    make_user("attacker@example.com")
    login("attacker@example.com")

    assert client.post(f"/student/cv/projects/{item_id}/delete").status_code == 404
    assert client.post(f"/student/cv/education/{item_id}/delete").status_code == 404
    assert (
        ResumeProject.query.count() == 1
        and ResumeProject.query.one().name == "Owner's project"
    )


def test_an_attacker_cannot_write_into_someone_elses_cv_by_guessing_ids(
    client, login, make_user
):
    owner_id = make_user("owner@example.com")
    owner_profile = StudentProfile.query.filter_by(user_id=owner_id).one()
    make_user("attacker@example.com")
    login("attacker@example.com")
    client.post(
        "/student/cv/projects/add", data={"name": "Mine", "resume_id": "1", "id": "1"}
    )  # extra fields are ignored

    owner_resume = Resume.query.filter_by(student_profile_id=owner_profile.id).first()
    assert owner_resume is None or owner_resume.projects == []
    assert ResumeProject.query.one().resume_id != getattr(owner_resume, "id", None)


def test_cv_changes_need_a_csrf_token():
    class CsrfOn(TestingConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfOn)
    with app.app_context():
        db.create_all()
        student = User(
            name="S", email="s@example.com", role="student", is_verified=True
        )
        student.set_password("Passw0rd123")
        db.session.add(student)
        db.session.flush()
        db.session.add(StudentProfile(user_id=student.id))
        db.session.commit()
        client = app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(student.id)
            session["_fresh"] = True
        assert client.get("/student/cv/").status_code == 200
        for path in (
            "/student/cv/summary",
            "/student/cv/projects/add",
            "/student/cv/education/import",
        ):
            assert (
                client.post(path, data={"name": "x", "summary": "x"}).status_code == 400
            ), path
        assert ResumeProject.query.count() == 0
        db.session.remove()
        db.drop_all()
