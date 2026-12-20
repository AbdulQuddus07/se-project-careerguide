import io

import pytest

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import Application, EmployerProfile, Job, StudentProfile, User

GET_ROUTES = [
    "/employer/applications",
    "/employer/applications/1",
    "/employer/applications/1/photo",
]


@pytest.mark.parametrize("path", GET_ROUTES + ["/employer/applications/1/status"])
def test_anonymous_visitors_are_sent_to_login(client, path):
    response = client.post(path) if path.endswith("/status") else client.get(path)

    assert response.status_code == 302 and "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("role", ["student", "admin"])
def test_other_roles_are_forbidden_everywhere_in_review(client, login, make_user, role):
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    for path in GET_ROUTES:
        assert client.get(path).status_code == 403, path
    assert (
        client.post(
            "/employer/applications/1/status", data={"status": "rejected"}
        ).status_code
        == 403
    )


def test_status_route_refuses_get(client, login, make_user):
    make_user("boss@example.com", role="employer")
    login("boss@example.com")

    assert client.get("/employer/applications/1/status").status_code == 405


def test_a_rival_employer_gets_404_on_every_application_route(
    client, login, make_user, make_listing, make_application, pdf_bytes, app
):
    from pathlib import Path

    owner = make_user("owner@example.com", role="employer")
    application = make_application(make_listing(owner))
    from app.utils.uploads import save_cv
    from werkzeug.datastructures import FileStorage

    stored, shown = save_cv(
        FileStorage(stream=io.BytesIO(pdf_bytes), filename="cv.pdf"),
        app.config["UPLOAD_FOLDER"],
    )
    application.cv_filename, application.cv_original_name = stored, shown
    db.session.commit()
    make_user("rival@example.com", role="employer")
    login("rival@example.com")
    base = f"/employer/applications/{application.id}"

    assert client.get(base).status_code == 404
    assert client.get(base + "/photo").status_code == 404
    assert client.post(base + "/status", data={"status": "rejected"}).status_code == 404
    assert client.get(f"/applications/{application.id}/cv").status_code == 404
    assert b"Sara Student" not in client.get("/employer/applications").data
    db.session.expire_all()
    assert db.session.get(Application, application.id).status == "pending"
    assert (Path(app.config["UPLOAD_FOLDER"]) / "cvs" / stored).exists()


def test_a_student_cannot_change_their_own_status(
    client, login, make_user, make_listing, make_application
):
    owner = make_user("owner@example.com", role="employer")
    application = make_application(make_listing(owner), student_email="stu@example.com")
    login("stu@example.com")

    assert (
        client.post(
            f"/employer/applications/{application.id}/status",
            data={"status": "accepted"},
        ).status_code
        == 403
    )
    db.session.expire_all()
    assert db.session.get(Application, application.id).status == "pending"


@pytest.mark.parametrize(
    "payload",
    [
        "accepted'; DROP TABLE applications; --",
        "<script>",
        "x" * 5000,
        "PENDING",
        "Shortlisted",
    ],
)
def test_hostile_status_values_change_nothing(
    client, login, make_user, make_listing, make_application, payload
):
    owner = make_user("owner@example.com", role="employer")
    application = make_application(make_listing(owner))
    login("owner@example.com")
    response = client.post(
        f"/employer/applications/{application.id}/status",
        data={"status": payload},
        follow_redirects=True,
    )

    assert response.status_code == 200 and b"cannot be changed" in response.data
    assert (
        Application.query.count() == 1
        and db.session.get(Application, application.id).status == "pending"
    )


@pytest.mark.parametrize(
    "payload", ["' OR 1=1 --", "%", "_", "\\", "<script>alert(1)</script>"]
)
def test_hostile_search_text_is_harmless(
    client, login, make_user, make_listing, make_application, payload
):
    owner = make_user("owner@example.com", role="employer")
    make_application(make_listing(owner))
    login("owner@example.com")
    response = client.get("/employer/applications", query_string={"q": payload})

    assert (
        response.status_code == 200
        and b"<script>alert(1)</script>" not in response.data
    )
    assert b"Sara Student" not in response.data


def test_status_changes_need_a_csrf_token():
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
        ep = EmployerProfile(user_id=employer.id, company_name="Co")
        sp = StudentProfile(user_id=student.id)
        db.session.add_all([ep, sp])
        db.session.flush()
        job = Job(
            employer_profile_id=ep.id,
            title="T",
            description="Sample listing. " + "x" * 40,
            job_type="full-time",
        )
        db.session.add(job)
        db.session.flush()
        application = Application(student_profile_id=sp.id, job_id=job.id)
        db.session.add(application)
        db.session.commit()
        client = app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(employer.id)
            session["_fresh"] = True
        assert client.get(f"/employer/applications/{application.id}").status_code == 200
        assert (
            client.post(
                f"/employer/applications/{application.id}/status",
                data={"status": "rejected"},
            ).status_code
            == 400
        )
        assert db.session.get(Application, application.id).status == "pending"
        db.session.remove()
        db.drop_all()
