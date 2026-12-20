import re

import pytest

from app.extensions import db
from app.models import Application, EmployerProfile, Job, User
from app.services import listings as listing_service


def _student(client, login, make_user, email="s@example.com"):
    make_user(email)
    login(email)


def _titles(page: bytes) -> list[str]:
    return re.findall(r'<h2 class="h5 mb-1"><a [^>]*>([^<]+)</a>', page.decode())


def test_job_browse_page_lists_sample_jobs_newest_first(
    seeded, client, login, make_user
):
    _student(client, login, make_user)
    response = client.get("/student/jobs")

    assert response.status_code == 200
    titles = _titles(response.data)
    assert len(titles) == 9  # first page of 11 seeded jobs
    assert b"2" in re.search(
        rb'aria-label="Pagination".*?</nav>', response.data, re.S
    ).group(0)
    assert b"sample data" in response.data.lower()


def test_internships_have_their_own_tab(seeded, client, login, make_user):
    _student(client, login, make_user)
    page = client.get("/student/internships").data

    assert len(_titles(page)) == 6 and b"Web Development Intern" in page
    assert (
        b'name="experience"' not in page
    )  # experience and type filters are for jobs only


def test_search_matches_title_or_company_case_insensitively(
    seeded, client, login, make_user
):
    _student(client, login, make_user)

    assert "Sample Data Analyst" in _titles(
        client.get("/student/jobs?q=data+ANALYST").data
    )
    by_company = _titles(client.get("/student/jobs?q=business+pakistan").data)
    assert by_company and all("Sample" in t for t in by_company)
    assert _titles(client.get("/student/jobs?q=zzzzzz").data) == []


def test_filters_narrow_the_results(seeded, client, login, make_user):
    _student(client, login, make_user)

    karachi = _titles(client.get("/student/jobs?location=Karachi").data)
    assert karachi and all(
        j.location == "Karachi" for j in Job.query.filter(Job.title.in_(karachi))
    )
    senior = client.get("/student/jobs?experience=mid").data
    assert {t for t in _titles(senior)} == {
        j.title for j in Job.query.filter_by(experience_level="mid")
    }
    part_time = _titles(client.get("/student/jobs?type=part-time").data)
    assert part_time == [j.title for j in Job.query.filter_by(job_type="part-time")]
    security = _titles(
        client.get("/student/jobs?category=Security&location=Islamabad").data
    )
    assert security == ["Sample Security Analyst"]


def test_filters_combine_with_search(seeded, client, login, make_user):
    _student(client, login, make_user)

    assert _titles(client.get("/student/jobs?q=developer&location=Lahore").data) == [
        "Sample Frontend Developer"
    ]


def test_pagination_keeps_filters_and_second_page_works(
    seeded, client, login, make_user
):
    _student(client, login, make_user)
    first = client.get("/student/jobs?q=sample").data.decode()
    second = client.get("/student/jobs?q=sample&page=2")

    assert "q=sample" in first and "page=2" in first
    assert second.status_code == 200 and len(_titles(second.data)) == 2


@pytest.mark.parametrize("page", ["0", "-3", "abc", "9999", ""])
def test_odd_page_numbers_never_break_the_page(seeded, client, login, make_user, page):
    _student(client, login, make_user)

    assert client.get(f"/student/jobs?page={page}").status_code == 200


@pytest.mark.parametrize(
    "payload", ["' OR 1=1 --", "%", "_", "\\", "'; DROP TABLE jobs; --", "a" * 500]
)
def test_hostile_search_text_is_treated_as_plain_text(
    seeded, client, login, make_user, payload
):
    _student(client, login, make_user)
    response = client.get("/student/jobs", query_string={"q": payload})

    assert response.status_code == 200
    assert _titles(response.data) == []  # no wildcard behaviour, no injection
    assert Job.query.count() == 11  # table intact


def test_search_text_is_escaped_in_the_page(seeded, client, login, make_user):
    _student(client, login, make_user)
    page = client.get(
        "/student/jobs", query_string={"q": '"><script>alert(1)</script>'}
    ).data

    assert b"<script>alert(1)</script>" not in page


def test_detail_page_shows_the_listing(seeded, client, login, make_user):
    _student(client, login, make_user)
    job = Job.query.filter_by(title="Sample Backend Developer").one()
    page = client.get(f"/student/jobs/{job.id}").data.decode()

    assert (
        "Sample Backend Developer" in page
        and "PKR 100,000 to 160,000 per month" in page
    )
    assert "Send application" in page and 'enctype="multipart/form-data"' in page


def test_closed_unverified_and_deactivated_listings_are_hidden(
    seeded, client, login, make_user
):
    _student(client, login, make_user)
    job = Job.query.filter_by(title="Sample Backend Developer").one()
    employer_user = db.session.get(
        User, db.session.get(EmployerProfile, job.employer_profile_id).user_id
    )

    job.is_active = False
    db.session.commit()
    assert client.get(f"/student/jobs/{job.id}").status_code == 404
    assert "Sample Backend Developer" not in _titles(
        client.get("/student/jobs?q=backend").data
    )

    job.is_active = True
    employer_user.is_verified = False
    db.session.commit()
    assert client.get(f"/student/jobs/{job.id}").status_code == 404
    assert _titles(client.get("/student/jobs?q=sample+tech").data) == []

    employer_user.is_verified = True
    employer_user.is_active = False
    db.session.commit()
    assert client.get(f"/student/jobs/{job.id}").status_code == 404


def test_unknown_listing_and_kind(seeded, client, login, make_user):
    _student(client, login, make_user)

    assert client.get("/student/jobs/99999").status_code == 404
    assert client.get("/student/internships/99999").status_code == 404
    assert client.get("/student/widgets").status_code == 404


def test_applied_badge_appears_on_browse(seeded, client, login, make_user, pdf_bytes):
    _student(client, login, make_user)
    job = Job.query.filter_by(title="Sample Backend Developer").one()
    client.post(
        f"/student/jobs/{job.id}/apply",
        data={"cv": (__import__("io").BytesIO(pdf_bytes), "cv.pdf")},
        content_type="multipart/form-data",
    )

    assert b"Applied" in client.get("/student/jobs?q=backend").data
    assert Application.query.count() == 1


def test_titles_with_html_are_escaped(seeded, client, login, make_user, make_listing):
    employer_id = make_user("emp@example.com", role="employer")
    make_listing(employer_id, title="<script>alert(1)</script> Developer")
    _student(client, login, make_user)
    page = client.get("/student/jobs?q=developer").data

    assert b"<script>alert(1)</script>" not in page and b"&lt;script&gt;" in page


def test_filter_options_only_come_from_visible_listings(seeded):
    options = listing_service.filter_options("jobs")

    assert options["categories"] == [
        "Business",
        "Data",
        "Design",
        "Infrastructure",
        "Marketing",
        "Security",
        "Technology",
    ]
    assert options["locations"] == ["Islamabad", "Karachi", "Lahore", "Remote"]
