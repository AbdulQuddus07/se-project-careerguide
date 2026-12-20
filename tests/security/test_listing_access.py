import pytest

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import EmployerProfile, Job, StudentProfile, User

STUDENT_ONLY = [
    "/student/jobs",
    "/student/internships",
    "/student/applications",
    "/student/jobs/1",
    "/student/internships/1",
]
EMPLOYER_ONLY = [
    "/employer/jobs",
    "/employer/internships",
    "/employer/jobs/new",
    "/employer/internships/new",
    "/employer/jobs/1/edit",
]


@pytest.mark.parametrize("path", STUDENT_ONLY + EMPLOYER_ONLY + ["/notifications/"])
def test_anonymous_visitors_are_sent_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 302 and "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("role", ["employer", "admin"])
@pytest.mark.parametrize("path", STUDENT_ONLY)
def test_student_pages_are_forbidden_to_other_roles(
    client, login, make_user, role, path
):
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    assert client.get(path).status_code == 403


@pytest.mark.parametrize("role", ["student", "admin"])
@pytest.mark.parametrize("path", EMPLOYER_ONLY)
def test_employer_pages_are_forbidden_to_other_roles(
    client, login, make_user, role, path
):
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    assert client.get(path).status_code == 403


@pytest.mark.parametrize("role", ["student", "admin"])
def test_other_roles_cannot_change_employer_listings(
    client, login, make_user, make_listing, role
):
    owner = make_user("owner@example.com", role="employer")
    job = make_listing(owner)
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    for path in (f"/employer/jobs/{job.id}/toggle", f"/employer/jobs/{job.id}/delete"):
        assert client.post(path).status_code == 403
    assert Job.query.one().is_active is True


@pytest.mark.parametrize(
    "path",
    [
        "/employer/jobs/1/toggle",
        "/employer/jobs/1/delete",
        "/student/jobs/1/apply",
        "/notifications/read-all",
        "/notifications/1/read",
    ],
)
def test_state_changing_routes_refuse_get(client, login, make_user, path):
    make_user("any@example.com", role="employer")
    login("any@example.com")

    assert client.get(path).status_code == 405


def test_cv_files_are_not_reachable_through_static_urls(
    client, login, make_user, make_listing, pdf_bytes
):
    import io

    owner = make_user("owner@example.com", role="employer")
    job = make_listing(owner)
    make_user("stu@example.com")
    login("stu@example.com")
    client.post(
        f"/student/jobs/{job.id}/apply",
        data={"cv": (io.BytesIO(pdf_bytes), "cv.pdf")},
        content_type="multipart/form-data",
    )
    from app.models import Application

    stored = Application.query.one().cv_filename
    for url in (
        f"/static/{stored}",
        f"/static/cvs/{stored}",
        f"/uploads/cvs/{stored}",
        f"/cvs/{stored}",
    ):
        assert client.get(url).status_code == 404


def test_listing_forms_need_a_csrf_token():
    class CsrfOn(TestingConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfOn)
    with app.app_context():
        db.create_all()
        employer = User(
            name="E", email="e@example.com", role="employer", is_verified=True
        )
        employer.set_password("Passw0rd123")
        student = User(
            name="S", email="s@example.com", role="student", is_verified=True
        )
        student.set_password("Passw0rd123")
        db.session.add_all([employer, student])
        db.session.flush()
        profile = EmployerProfile(user_id=employer.id, company_name="Co")
        db.session.add_all([profile, StudentProfile(user_id=student.id)])
        db.session.flush()
        job = Job(
            employer_profile_id=profile.id,
            title="T",
            description="Sample listing. " + "x" * 40,
            job_type="full-time",
        )
        db.session.add(job)
        db.session.commit()
        jid = job.id
        for user, requests in (
            (
                employer,
                [
                    ("post", "/employer/jobs/new"),
                    ("post", f"/employer/jobs/{jid}/toggle"),
                    ("post", f"/employer/jobs/{jid}/delete"),
                ],
            ),
            (student, [("post", f"/student/jobs/{jid}/apply")]),
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["_user_id"] = str(user.id)
                session["_fresh"] = True
            for method, path in requests:
                assert (
                    getattr(client, method)(path, data={"title": "x"}).status_code
                    == 400
                ), path
        assert Job.query.one().is_active is True
        db.session.remove()
        db.drop_all()
