import io
import re

import pytest
from pypdf import PdfReader

from app.extensions import db
from app.models import (
    Application,
    Education,
    Resume,
    ResumeExperience,
    ResumeProject,
    StudentProfile,
)
from app.services.profile import upsert_skill

VALID = {
    "education": {
        "institution": "FAST University",
        "degree": "BS Computer Science",
        "start_year": "2022",
        "end_year": "2026",
    },
    "experience": {
        "position": "Intern",
        "organization": "Acme",
        "start_date": "Jun 2025",
        "end_date": "Aug 2025",
        "description": "Built things",
    },
    "projects": {
        "name": "CareerGuide",
        "description": "A career app",
        "link": "https://example.com/project",
    },
    "certifications": {"name": "Data Analytics", "issuer": "Google", "year": "2025"},
}
TITLE_FIELD = {
    "education": "degree",
    "experience": "position",
    "projects": "name",
    "certifications": "name",
}


def _student(client, login, make_user, email="stu@example.com", name="Sara Khan"):
    user_id = make_user(email, name=name)
    login(email)
    return StudentProfile.query.filter_by(user_id=user_id).one()


def _pdf_text(response_data: bytes) -> str:
    return "\n".join(
        page.extract_text() for page in PdfReader(io.BytesIO(response_data)).pages
    )


def test_builder_page_shows_contact_details_sections_and_checklist(
    client, login, make_user
):
    profile = _student(client, login, make_user)
    profile.phone = "0300 1234567"
    db.session.commit()
    page = client.get("/student/cv/").data.decode()

    for expected in (
        "CV builder",
        "Sara Khan",
        "stu@example.com",
        "0300 1234567",
        "Career objective",
        "Education",
        "Work experience",
        "Projects",
        "Certifications",
        "CV checklist",
        "Download PDF",
        "Preview",
    ):
        assert expected in page, expected
    assert Resume.query.count() == 1  # created on first visit


def test_objective_is_saved_and_limited(client, login, make_user):
    profile = _student(client, login, make_user)

    assert (
        client.post(
            "/student/cv/summary", data={"summary": "  I want to build software.  "}
        ).status_code
        == 302
    )
    assert Resume.query.one().summary == "I want to build software."
    too_long = client.post("/student/cv/summary", data={"summary": "x" * 601})
    assert too_long.status_code == 200 and b"under 600 characters" in too_long.data
    assert Resume.query.one().summary == "I want to build software."
    client.post("/student/cv/summary", data={"summary": ""})
    assert Resume.query.one().summary is None and profile.id


@pytest.mark.parametrize("section", list(VALID))
def test_each_section_can_be_added_and_removed(client, login, make_user, section):
    _student(client, login, make_user)

    assert (
        client.post(f"/student/cv/{section}/add", data=VALID[section]).status_code
        == 302
    )
    page = client.get("/student/cv/").data.decode()
    assert VALID[section][TITLE_FIELD[section]] in page
    resume = Resume.query.one()
    item = getattr(resume, section)[0]
    assert client.post(f"/student/cv/{section}/{item.id}/delete").status_code == 302
    assert getattr(Resume.query.one(), section) == []


@pytest.mark.parametrize(
    ("section", "bad"),
    [
        ("education", {**VALID["education"], "institution": ""}),
        ("education", {**VALID["education"], "degree": ""}),
        ("education", {**VALID["education"], "start_year": "2026", "end_year": "2020"}),
        ("education", {**VALID["education"], "start_year": "1800"}),
        ("experience", {**VALID["experience"], "position": ""}),
        ("experience", {**VALID["experience"], "organization": ""}),
        ("experience", {**VALID["experience"], "description": "x" * 1001}),
        ("projects", {**VALID["projects"], "name": ""}),
        ("projects", {**VALID["projects"], "link": "javascript:alert(1)"}),
        ("projects", {**VALID["projects"], "link": "ftp://example.com"}),
        ("projects", {**VALID["projects"], "link": "https://a.com/x y"}),
        ("projects", {**VALID["projects"], "link": 'https://a.com/"onmouseover="x'}),
        ("certifications", {**VALID["certifications"], "name": ""}),
        ("certifications", {**VALID["certifications"], "year": "3000"}),
    ],
)
def test_invalid_entries_are_rejected_and_nothing_is_saved(
    client, login, make_user, section, bad
):
    _student(client, login, make_user)
    response = client.post(f"/student/cv/{section}/add", data=bad)

    assert response.status_code == 200
    assert not getattr(Resume.query.one(), section)


def test_optional_fields_may_be_left_empty(client, login, make_user):
    _student(client, login, make_user)
    client.post("/student/cv/projects/add", data={"name": "Only a name"})
    client.post(
        "/student/cv/experience/add",
        data={"position": "Helper", "organization": "Shop"},
    )

    project = ResumeProject.query.one()
    assert project.link is None and project.description is None
    assert ResumeExperience.query.one().start_date is None


def test_the_eleventh_entry_in_a_section_is_refused(client, login, make_user):
    _student(client, login, make_user)
    for index in range(10):
        client.post("/student/cv/certifications/add", data={"name": f"Cert {index}"})
    response = client.post(
        "/student/cv/certifications/add", data={"name": "Eleven"}, follow_redirects=True
    )

    assert (
        b"up to 10 entries" in response.data
        and len(Resume.query.one().certifications) == 10
    )
    assert b"reached the limit of 10" in response.data


def test_education_can_be_imported_from_the_profile_once(client, login, make_user):
    profile = _student(client, login, make_user)
    assert b"Import education from my profile" not in client.get("/student/cv/").data
    db.session.add(
        Education(
            student_profile_id=profile.id,
            institution="FAST",
            degree="BS",
            field_of_study="Software Engineering",
            start_year=2022,
            end_year=2026,
        )
    )
    db.session.commit()
    assert b"Import education from my profile" in client.get("/student/cv/").data

    first = client.post("/student/cv/education/import", follow_redirects=True)
    second = client.post("/student/cv/education/import", follow_redirects=True)

    assert (
        b"Added 1 education entry" in first.data
        and b"Nothing new to import" in second.data
    )
    assert [e.degree for e in Resume.query.one().education] == [
        "BS, Software Engineering"
    ]


def test_preview_shows_the_cv_content(client, login, make_user, make_skills):
    profile = _student(client, login, make_user)
    upsert_skill(profile, make_skills()["Python"], 4)
    client.post("/student/cv/summary", data={"summary": "A keen graduate."})
    for section, data in VALID.items():
        client.post(f"/student/cv/{section}/add", data=data)
    page = client.get("/student/cv/preview").data.decode()

    for expected in (
        "Sara Khan",
        "A keen graduate.",
        "BS Computer Science",
        "FAST University",
        "Python (Advanced)",
        "Intern",
        "Acme",
        "CareerGuide",
        "https://example.com/project",
        "Data Analytics",
        "Download PDF",
    ):
        assert expected in page, expected
    assert 'rel="noopener noreferrer"' in page


def test_preview_of_an_empty_cv_explains_itself(client, login, make_user):
    _student(client, login, make_user)

    assert b"Your CV has no content yet" in client.get("/student/cv/preview").data


def test_student_text_is_escaped_on_the_builder_and_preview(client, login, make_user):
    _student(client, login, make_user, name="<script>alert(1)</script>")
    client.post("/student/cv/summary", data={"summary": "<img src=x onerror=alert(1)>"})
    client.post(
        "/student/cv/projects/add",
        data={"name": "<b>bold</b>", "description": "<script>steal()</script>"},
    )
    pages = client.get("/student/cv/").data + client.get("/student/cv/preview").data

    for raw in (
        b"<script>alert(1)</script>",
        b"<img src=x",
        b"<b>bold</b>",
        b"<script>steal()</script>",
    ):
        assert raw not in pages


def test_download_is_a_pdf_with_the_correct_data(client, login, make_user, make_skills):
    profile = _student(client, login, make_user)
    profile.phone = "0300 1234567"
    db.session.commit()
    skills = make_skills()
    upsert_skill(profile, skills["Python"], 4)
    upsert_skill(profile, skills["Communication"], 3)
    client.post("/student/cv/summary", data={"summary": "A keen graduate."})
    for section, data in VALID.items():
        client.post(f"/student/cv/{section}/add", data=data)
    response = client.get("/student/cv/download")
    text = _pdf_text(response.data)

    assert (
        response.status_code == 200
        and response.mimetype == "application/pdf"
        and response.data.startswith(b"%PDF-")
    )
    assert (
        'attachment; filename="Sara_Khan_CV.pdf"'
        == response.headers["Content-Disposition"]
    )
    assert "no-store" in response.headers["Cache-Control"]
    for expected in (
        "Sara Khan",
        "stu@example.com | 0300 1234567",
        "A keen graduate.",
        "BS Computer Science",
        "FAST University | 2022 - 2026",
        "Technical: Python (Advanced)",
        "Soft skills: Communication (Intermediate)",
        "Intern",
        "Acme | Jun 2025 - Aug 2025",
        "Built things",
        "CareerGuide",
        "https://example.com/project",
        "Data Analytics",
        "Google | 2025",
    ):
        assert expected in text, expected


def test_download_filename_is_sanitised(client, login, make_user):
    _student(client, login, make_user, name='Sára O\'Neil/../"x"')
    header = client.get("/student/cv/download").headers["Content-Disposition"]

    assert re.fullmatch(r'attachment; filename="[A-Za-z0-9_]+_CV\.pdf"', header), header


def test_preview_and_pdf_show_the_same_entries(client, login, make_user):
    _student(client, login, make_user)
    for section, data in VALID.items():
        client.post(f"/student/cv/{section}/add", data=data)
    preview = client.get("/student/cv/preview").data.decode()
    text = _pdf_text(client.get("/student/cv/download").data)

    for title in ("BS Computer Science", "Intern", "CareerGuide", "Data Analytics"):
        assert title in preview and title in text


def test_changes_show_up_in_the_next_download(client, login, make_user):
    _student(client, login, make_user)
    client.post("/student/cv/projects/add", data={"name": "Temporary Project"})
    assert "Temporary Project" in _pdf_text(client.get("/student/cv/download").data)
    client.post(f"/student/cv/projects/{ResumeProject.query.one().id}/delete")

    assert "Temporary Project" not in _pdf_text(client.get("/student/cv/download").data)


def test_html_in_cv_text_is_plain_text_in_the_pdf(client, login, make_user):
    _student(client, login, make_user)
    client.post(
        "/student/cv/projects/add",
        data={
            "name": "<b>Bold</b> <img src='file:///etc/passwd'/>",
            "description": "A & B",
        },
    )
    text = _pdf_text(client.get("/student/cv/download").data)

    assert (
        "<b>Bold</b>" in text
        and "<img src='file:///etc/passwd'/>" in text
        and "A & B" in text
        and "root:" not in text
    )


def test_every_student_gets_only_their_own_cv(client, login, make_user):
    _student(client, login, make_user, "a@example.com", "Alice Anders")
    client.post("/student/cv/projects/add", data={"name": "Alice Secret Project"})
    client.post("/auth/logout")
    make_user("b@example.com", name="Bob Brown")
    login("b@example.com")
    client.post("/student/cv/projects/add", data={"name": "Bob Project"})
    text = _pdf_text(client.get("/student/cv/download").data)
    page = client.get("/student/cv/").data.decode()

    assert "Bob Project" in text and "Alice" not in text and "Alice" not in page
    assert Resume.query.count() == 2


# ---------- applying with the built CV ----------
def _employer_listing(make_user, make_listing):
    employer_id = make_user("boss@example.com", role="employer")
    return make_listing(employer_id)


def _fill_cv(client):
    client.post("/student/cv/summary", data={"summary": "A keen graduate."})
    client.post("/student/cv/projects/add", data={"name": "CareerGuide"})


def test_the_apply_page_offers_the_built_cv_only_when_there_is_one(
    client, login, make_user, make_listing
):
    job = _employer_listing(make_user, make_listing)
    _student(client, login, make_user)

    before = client.get(f"/student/jobs/{job.id}").data
    assert b"Use my CV from the CV builder" not in before and b"Build one" in before
    _fill_cv(client)
    after = client.get(f"/student/jobs/{job.id}").data
    assert b"Use my CV from the CV builder" in after and b"Build one" not in after


def test_apply_with_the_built_cv_attaches_a_pdf_snapshot(
    client, login, make_user, make_listing, app
):
    job = _employer_listing(make_user, make_listing)
    _student(client, login, make_user)
    _fill_cv(client)
    response = client.post(
        f"/student/jobs/{job.id}/apply",
        data={"use_built_cv": "y", "cover_note": "Hello"},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    application = Application.query.one()
    assert (
        application.resume_id == Resume.query.one().id
        and application.cv_filename.endswith(".pdf")
    )
    assert (
        application.cv_original_name == "Sara_Khan_CV.pdf"
        and application.cover_note == "Hello"
    )
    snapshot = client.get(f"/applications/{application.id}/cv")
    assert snapshot.status_code == 200 and "CareerGuide" in _pdf_text(snapshot.data)

    client.post(
        f"/student/cv/projects/{ResumeProject.query.one().id}/delete"
    )  # edit the CV afterwards
    assert "CareerGuide" in _pdf_text(
        client.get(f"/applications/{application.id}/cv").data
    )  # the employer's copy is unchanged
    assert "CareerGuide" not in _pdf_text(client.get("/student/cv/download").data)


def test_the_employer_can_download_the_built_cv(client, login, make_user, make_listing):
    job = _employer_listing(make_user, make_listing)
    _student(client, login, make_user)
    _fill_cv(client)
    client.post(
        f"/student/jobs/{job.id}/apply",
        data={"use_built_cv": "y"},
        content_type="multipart/form-data",
    )
    application = Application.query.one()
    client.post("/auth/logout")
    login("boss@example.com")
    response = client.get(f"/applications/{application.id}/cv")

    assert (
        response.status_code == 200
        and "Sara Khan" in _pdf_text(response.data)
        and response.mimetype == "application/pdf"
    )


def test_apply_needs_exactly_one_cv_choice(
    client, login, make_user, make_listing, pdf_bytes
):
    job = _employer_listing(make_user, make_listing)
    _student(client, login, make_user)
    _fill_cv(client)

    both = client.post(
        f"/student/jobs/{job.id}/apply",
        data={"use_built_cv": "y", "cv": (io.BytesIO(pdf_bytes), "cv.pdf")},
        content_type="multipart/form-data",
    )
    neither = client.post(
        f"/student/jobs/{job.id}/apply",
        data={"cover_note": "hi"},
        content_type="multipart/form-data",
    )

    assert (
        b"either an uploaded file or your built CV" in both.data
        and b"Please attach your CV" in neither.data
    )
    assert Application.query.count() == 0


def test_an_empty_built_cv_cannot_be_sent(client, login, make_user, make_listing):
    job = _employer_listing(make_user, make_listing)
    _student(client, login, make_user)
    response = client.post(
        f"/student/jobs/{job.id}/apply",
        data={"use_built_cv": "y"},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert b"Your CV is empty" in response.data and Application.query.count() == 0


def test_uploaded_files_still_work_alongside_the_built_cv(
    client, login, make_user, make_listing, pdf_bytes
):
    job = _employer_listing(make_user, make_listing)
    _student(client, login, make_user)
    _fill_cv(client)
    client.post(
        f"/student/jobs/{job.id}/apply",
        data={"cv": (io.BytesIO(pdf_bytes), "mine.pdf")},
        content_type="multipart/form-data",
    )
    application = Application.query.one()

    assert application.resume_id is None and application.cv_original_name == "mine.pdf"


def test_applying_to_an_internship_with_the_built_cv(
    client, login, make_user, make_listing
):
    employer_id = make_user("boss@example.com", role="employer")
    internship = make_listing(employer_id, "internships")
    _student(client, login, make_user)
    _fill_cv(client)
    client.post(
        f"/student/internships/{internship.id}/apply",
        data={"use_built_cv": "y"},
        content_type="multipart/form-data",
    )

    application = Application.query.one()
    assert (
        application.internship_id == internship.id
        and application.resume_id
        and application.cv_filename.endswith(".pdf")
    )
