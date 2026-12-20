import io
from pathlib import Path

from app.extensions import db
from app.models import Application, CareerCategory, Internship, Job, StudentProfile

JOB = {
    "title": "Backend Engineer",
    "category": "Technology",
    "location": "Karachi",
    "job_type": "full-time",
    "experience_level": "junior",
    "salary_min": "100000",
    "salary_max": "150000",
    "description": "Build and run our services with a friendly team of engineers.",
    "requirements": "Python",
}
INTERN = {
    "title": "Data Intern",
    "category": "Data",
    "location": "Lahore",
    "duration_months": "3",
    "stipend": "25000",
    "description": "Help analysts clean and explore data for real projects here.",
    "requirements": "",
}


def _employer(client, login, make_user, verified=True, email="emp@example.com"):
    user_id = make_user(email, role="employer", verified=verified)
    (
        db.session.add_all(
            [CareerCategory(name="Technology"), CareerCategory(name="Data")]
        )
        if not CareerCategory.query.count()
        else None
    )
    db.session.commit()
    login(email)
    return user_id


def test_employer_posts_edits_closes_reopens_and_deletes_a_job(
    client, login, make_user
):
    _employer(client, login, make_user)

    assert client.post("/employer/jobs/new", data=JOB).status_code == 302
    job = Job.query.one()
    assert (
        job.title == "Backend Engineer"
        and job.source == "employer"
        and job.salary_max == 150000
        and job.is_active
    )
    assert b"Backend Engineer" in client.get("/employer/jobs").data

    client.post(
        f"/employer/jobs/{job.id}/edit",
        data={**JOB, "title": "Senior Backend Engineer", "experience_level": "senior"},
    )
    db.session.expire_all()
    assert (
        db.session.get(Job, job.id).title == "Senior Backend Engineer"
        and db.session.get(Job, job.id).experience_level == "senior"
    )

    client.post(f"/employer/jobs/{job.id}/toggle")
    db.session.expire_all()
    assert db.session.get(Job, job.id).is_active is False
    client.post(f"/employer/jobs/{job.id}/toggle")
    db.session.expire_all()
    assert db.session.get(Job, job.id).is_active is True

    client.post(f"/employer/jobs/{job.id}/delete")
    assert Job.query.count() == 0


def test_employer_posts_an_internship(client, login, make_user):
    _employer(client, login, make_user)

    assert client.post("/employer/internships/new", data=INTERN).status_code == 302
    internship = Internship.query.one()
    assert (
        internship.duration_months == 3
        and internship.stipend == 25000
        and internship.requirements is None
    )


def test_invalid_listings_are_rejected(client, login, make_user):
    _employer(client, login, make_user)
    cases = [
        {**JOB, "title": "ab"},
        {**JOB, "description": "too short"},
        {**JOB, "category": "Not A Category"},
        {**JOB, "category": ""},
        {**JOB, "salary_min": "200000", "salary_max": "100000"},
        {**JOB, "job_type": "slave-labour"},
        {**JOB, "location": ""},
    ]
    for data in cases:
        assert client.post("/employer/jobs/new", data=data).status_code == 200, data
    assert (
        client.post(
            "/employer/internships/new", data={**INTERN, "duration_months": "99"}
        ).status_code
        == 200
    )
    assert Job.query.count() == 0 and Internship.query.count() == 0


def test_unverified_employers_cannot_post_or_change_anything(
    client, login, make_user, make_listing
):
    employer_id = _employer(client, login, make_user, verified=False)
    job = make_listing(employer_id)

    assert (
        b"waiting for administrator verification" in client.get("/employer/jobs").data
    )
    assert b"Post a job" not in client.get("/employer/jobs").data
    for method, path, data in (
        ("post", "/employer/jobs/new", JOB),
        ("post", f"/employer/jobs/{job.id}/edit", JOB),
        ("post", f"/employer/jobs/{job.id}/toggle", {}),
        ("post", f"/employer/jobs/{job.id}/delete", {}),
    ):
        response = getattr(client, method)(path, data=data)
        assert response.status_code == 302 and response.headers["Location"].endswith(
            "/employer/dashboard"
        ), path
    assert Job.query.count() == 1 and Job.query.one().is_active is True


def test_employers_cannot_touch_each_others_listings(
    client, login, make_user, make_listing
):
    owner_id = make_user("owner@example.com", role="employer")
    job = make_listing(owner_id)
    _employer(client, login, make_user, email="rival@example.com")

    for path in (f"/employer/jobs/{job.id}/edit",):
        assert client.get(path).status_code == 404
        assert client.post(path, data={**JOB, "title": "Hacked"}).status_code == 404
    assert client.post(f"/employer/jobs/{job.id}/toggle").status_code == 404
    assert client.post(f"/employer/jobs/{job.id}/delete").status_code == 404
    db.session.expire_all()
    assert (
        db.session.get(Job, job.id).title == "Test Role"
        and db.session.get(Job, job.id).is_active
    )
    assert b"Test Role" not in client.get("/employer/jobs").data


def test_job_and_internship_ids_are_not_interchangeable(
    client, login, make_user, make_listing
):
    employer_id = _employer(client, login, make_user)
    job = make_listing(employer_id)

    assert Internship.query.count() == 0
    assert client.get(f"/employer/internships/{job.id}/edit").status_code == 404
    assert client.post(f"/employer/internships/{job.id}/delete").status_code == 404
    assert Job.query.count() == 1


def test_closing_a_listing_hides_it_from_students(
    client, login, make_user, make_listing
):
    employer_id = make_user("emp@example.com", role="employer")
    job = make_listing(employer_id)
    make_user("stu@example.com")

    login("stu@example.com")
    assert client.get(f"/student/jobs/{job.id}").status_code == 200
    client.post("/auth/logout")
    login("emp@example.com")
    client.post(f"/employer/jobs/{job.id}/toggle")
    client.post("/auth/logout")
    login("stu@example.com")

    assert client.get(f"/student/jobs/{job.id}").status_code == 404


def test_listing_page_shows_applicant_counts(
    client, login, make_user, make_listing, pdf_bytes
):
    employer_id = _employer(client, login, make_user)
    job = make_listing(employer_id)
    for index in range(2):
        user_id = make_user(f"s{index}@example.com")
        profile = StudentProfile.query.filter_by(user_id=user_id).one()
        db.session.add(Application(student_profile_id=profile.id, job_id=job.id))
    db.session.commit()
    page = client.get("/employer/jobs").data.decode()

    assert (
        f'href="/employer/applications?kind=jobs&amp;listing={job.id}">2</a>' in page
    )  # count links to that listing's applicants
    assert "Its 2 application(s) will be removed too" in page


def test_deleting_a_listing_removes_applications_and_cv_files(
    client, login, make_user, make_listing, pdf_bytes, app
):
    employer_id = make_user("emp@example.com", role="employer")
    job = make_listing(employer_id)
    make_user("stu@example.com")
    login("stu@example.com")
    client.post(
        f"/student/jobs/{job.id}/apply",
        data={"cv": (io.BytesIO(pdf_bytes), "cv.pdf")},
        content_type="multipart/form-data",
    )
    cv_dir = Path(app.config["UPLOAD_FOLDER"]) / "cvs"
    assert len(list(cv_dir.glob("*.pdf"))) == 1 and Application.query.count() == 1

    client.post("/auth/logout")
    login("emp@example.com")
    client.post(f"/employer/jobs/{job.id}/delete")

    assert Application.query.count() == 0 and list(cv_dir.glob("*.pdf")) == []


def test_dashboard_counts(client, login, make_user, make_listing):
    employer_id = _employer(client, login, make_user)
    make_listing(employer_id)
    make_listing(employer_id, is_active=False)
    make_listing(employer_id, "internships")
    page = client.get("/employer/dashboard").data.decode()

    assert (
        "Open jobs" in page
        and "Open internships" in page
        and "Applications received" in page
    )
    import re

    assert re.findall(r"stat-value[^>]*>([^<]+)<", page)[:4] == [
        "Verified",
        "1",
        "1",
        "0",
    ]


def test_listing_text_is_escaped(client, login, make_user, make_listing):
    employer_id = _employer(client, login, make_user)
    make_listing(employer_id, title="<img src=x onerror=alert(1)>")
    page = client.get("/employer/jobs").data

    assert b"<img src=x" not in page and b"&lt;img" in page
