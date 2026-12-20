import io
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Application, Notification, StudentProfile, User

MULTIPART = "multipart/form-data"


def _upload(data, name="cv.pdf", note=None):
    form = {"cv": (io.BytesIO(data), name)}
    if note is not None:
        form["cover_note"] = note
    return form


def _setup(make_user, make_listing, kind="jobs"):
    employer_id = make_user("boss@example.com", role="employer", name="Boss")
    listing = make_listing(employer_id, kind)
    student_id = make_user("stu@example.com", name="Sara Student")
    return employer_id, listing, student_id


def test_student_can_apply_for_a_job(
    client, login, make_user, make_listing, pdf_bytes, app
):
    employer_id, job, student_id = _setup(make_user, make_listing)
    login("stu@example.com")
    response = client.post(
        f"/student/jobs/{job.id}/apply",
        data=_upload(pdf_bytes, "Sara CV.pdf", "Hello!"),
        content_type=MULTIPART,
    )

    assert response.status_code == 302 and response.headers["Location"].endswith(
        "/student/applications"
    )
    application = Application.query.one()
    assert application.job_id == job.id and application.internship_id is None
    assert application.status == "pending" and application.cover_note == "Hello!"
    assert application.cv_original_name == "Sara_CV.pdf"
    stored = Path(app.config["UPLOAD_FOLDER"]) / "cvs" / application.cv_filename
    assert stored.read_bytes() == pdf_bytes and "Sara" not in application.cv_filename


def test_student_can_apply_for_an_internship(
    client, login, make_user, make_listing, docx_bytes
):
    _, internship, _ = _setup(make_user, make_listing, "internships")
    login("stu@example.com")
    client.post(
        f"/student/internships/{internship.id}/apply",
        data=_upload(docx_bytes, "cv.docx"),
        content_type=MULTIPART,
    )

    application = Application.query.one()
    assert application.internship_id == internship.id and application.job_id is None
    assert (
        application.cv_filename.endswith(".docx") and application.kind == "internships"
    )


def test_the_employer_is_notified(client, login, make_user, make_listing, pdf_bytes):
    employer_id, job, _ = _setup(make_user, make_listing)
    login("stu@example.com")
    client.post(
        f"/student/jobs/{job.id}/apply", data=_upload(pdf_bytes), content_type=MULTIPART
    )

    note = Notification.query.filter_by(user_id=employer_id).one()
    assert (
        note.title == "New application"
        and "Sara Student" in note.message
        and "Test Role" in note.message
    )
    assert note.link == "/employer/jobs" and note.is_read is False


def test_applying_twice_is_refused(
    client, login, make_user, make_listing, pdf_bytes, app
):
    _, job, _ = _setup(make_user, make_listing)
    login("stu@example.com")
    for _ in range(2):
        response = client.post(
            f"/student/jobs/{job.id}/apply",
            data=_upload(pdf_bytes),
            content_type=MULTIPART,
            follow_redirects=True,
        )

    assert b"already applied" in response.data
    assert Application.query.count() == 1
    assert (
        len(list((Path(app.config["UPLOAD_FOLDER"]) / "cvs").glob("*"))) == 1
    )  # no orphan file from the 2nd try
    assert Notification.query.count() == 1


def test_cv_is_required_and_must_be_a_real_document(
    client, login, make_user, make_listing, app
):
    _, job, _ = _setup(make_user, make_listing)
    login("stu@example.com")

    missing = client.post(
        f"/student/jobs/{job.id}/apply",
        data={"cover_note": "hi"},
        content_type=MULTIPART,
    )
    assert missing.status_code == 200 and b"Please attach your CV" in missing.data
    wrong_ext = client.post(
        f"/student/jobs/{job.id}/apply",
        data=_upload(b"hello", "cv.exe"),
        content_type=MULTIPART,
    )
    assert b"Only PDF or Word" in wrong_ext.data
    fake = client.post(
        f"/student/jobs/{job.id}/apply",
        data=_upload(b"<?php echo 1; ?>", "cv.pdf"),
        content_type=MULTIPART,
        follow_redirects=True,
    )
    assert b"Only PDF or Word" in fake.data
    assert Application.query.count() == 0
    assert (
        list(Path(app.config["UPLOAD_FOLDER"]).rglob("*.*")) == []
    )  # nothing was stored


def test_cover_note_length_is_limited(
    client, login, make_user, make_listing, pdf_bytes
):
    _, job, _ = _setup(make_user, make_listing)
    login("stu@example.com")
    response = client.post(
        f"/student/jobs/{job.id}/apply",
        data=_upload(pdf_bytes, note="x" * 1600),
        content_type=MULTIPART,
    )

    assert response.status_code == 200 and Application.query.count() == 0


def test_cannot_apply_to_a_closed_listing(
    client, login, make_user, make_listing, pdf_bytes
):
    _, job, _ = _setup(make_user, make_listing, "jobs")
    job.is_active = False
    db.session.commit()
    login("stu@example.com")

    assert (
        client.post(
            f"/student/jobs/{job.id}/apply",
            data=_upload(pdf_bytes),
            content_type=MULTIPART,
        ).status_code
        == 404
    )
    assert Application.query.count() == 0


def test_cannot_apply_to_an_unverified_employers_listing(
    client, login, make_user, make_listing, pdf_bytes
):
    employer_id, job, _ = _setup(make_user, make_listing)
    db.session.get(User, employer_id).is_verified = False
    db.session.commit()
    login("stu@example.com")

    assert (
        client.post(
            f"/student/jobs/{job.id}/apply",
            data=_upload(pdf_bytes),
            content_type=MULTIPART,
        ).status_code
        == 404
    )


def test_detail_page_switches_to_status_after_applying(
    client, login, make_user, make_listing, pdf_bytes
):
    _, job, _ = _setup(make_user, make_listing)
    login("stu@example.com")
    assert b"Send application" in client.get(f"/student/jobs/{job.id}").data
    client.post(
        f"/student/jobs/{job.id}/apply", data=_upload(pdf_bytes), content_type=MULTIPART
    )
    page = client.get(f"/student/jobs/{job.id}").data

    assert (
        b"You have applied" in page
        and b"Pending" in page
        and b"Send application" not in page
    )


def test_my_applications_page(client, login, make_user, make_listing, pdf_bytes):
    employer_id, job, _ = _setup(make_user, make_listing)
    internship = make_listing(employer_id, "internships", title="Test Intern")
    login("stu@example.com")
    assert b"No applications yet" in client.get("/student/applications").data
    client.post(
        f"/student/jobs/{job.id}/apply", data=_upload(pdf_bytes), content_type=MULTIPART
    )
    client.post(
        f"/student/internships/{internship.id}/apply",
        data=_upload(pdf_bytes),
        content_type=MULTIPART,
    )
    page = client.get("/student/applications").data.decode()

    assert (
        "Test Role" in page
        and "Test Intern" in page
        and "Job" in page
        and "Internship" in page
    )
    assert page.count("Pending") == 2 and "Test Company" in page


def test_students_only_see_their_own_applications(
    client, login, make_user, make_listing, pdf_bytes
):
    _, job, _ = _setup(make_user, make_listing)
    login("stu@example.com")
    client.post(
        f"/student/jobs/{job.id}/apply", data=_upload(pdf_bytes), content_type=MULTIPART
    )
    client.post("/auth/logout")
    make_user("other@example.com", name="Other")
    login("other@example.com")

    assert b"No applications yet" in client.get("/student/applications").data


@pytest.mark.parametrize(
    ("who", "role", "expected"),
    [
        ("stu@example.com", "student", 200),
        ("boss@example.com", "employer", 200),
        ("admin@example.com", "admin", 200),
        ("rival@example.com", "employer", 404),
        ("nosy@example.com", "student", 404),
    ],
)
def test_cv_download_permissions(
    client, login, make_user, make_listing, pdf_bytes, who, role, expected
):
    _, job, _ = _setup(make_user, make_listing)
    login("stu@example.com")
    client.post(
        f"/student/jobs/{job.id}/apply",
        data=_upload(pdf_bytes, "cv.pdf"),
        content_type=MULTIPART,
    )
    application = Application.query.one()
    client.post("/auth/logout")
    if who not in ("stu@example.com", "boss@example.com"):
        make_user(who, role=role)
    login(who)
    response = client.get(f"/applications/{application.id}/cv")

    assert response.status_code == expected
    if expected == 200:
        assert response.data == pdf_bytes
        assert (
            "attachment" in response.headers["Content-Disposition"]
            and response.mimetype == "application/pdf"
        )


def test_cv_download_requires_login_and_a_real_application(client, login, make_user):
    assert client.get("/applications/1/cv").status_code == 302
    make_user("x@example.com")
    login("x@example.com")
    assert client.get("/applications/999/cv").status_code == 404


def test_database_rejects_duplicate_and_malformed_applications(
    app, make_user, make_listing
):
    employer_id, job, student_id = _setup(make_user, make_listing)
    internship = make_listing(employer_id, "internships")
    profile = StudentProfile.query.filter_by(user_id=student_id).one()

    db.session.add(Application(student_profile_id=profile.id, job_id=job.id))
    db.session.commit()
    for bad in (
        Application(student_profile_id=profile.id, job_id=job.id),  # duplicate
        Application(
            student_profile_id=profile.id, job_id=job.id, internship_id=internship.id
        ),  # both
        Application(student_profile_id=profile.id),
    ):  # neither
        db.session.add(bad)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
    assert Application.query.count() == 1
