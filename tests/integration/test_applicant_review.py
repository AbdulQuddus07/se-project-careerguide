import io
import re

import pytest

from app.extensions import db
from app.models import Application, Education, Notification
from app.services.profile import upsert_skill


def _employer(make_user, email="boss@example.com", **kwargs):
    return make_user(email, role="employer", **kwargs)


def _titles(page):
    return re.findall(
        r"<strong>([^<]+)</strong><br><span class=\"small text-muted\">", page.decode()
    )


def test_employer_sees_only_applicants_to_their_own_listings(
    client, login, make_user, make_listing, make_application
):
    mine, other = _employer(make_user), _employer(make_user, "rival@example.com")
    make_application(make_listing(mine), student_name="Alice Mine")
    make_application(
        make_listing(mine, "internships"), "internships", student_name="Ian Intern"
    )
    make_application(make_listing(other), student_name="Zed Other")
    login("boss@example.com")
    page = client.get("/employer/applications").data

    assert (
        set(_titles(page)) == {"Alice Mine", "Ian Intern"} and b"Zed Other" not in page
    )


def test_status_chips_show_counts_and_filter(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    job = make_listing(employer)
    make_application(job, student_name="Pat Pending")
    make_application(job, student_name="Sam Shortlisted", status="shortlisted")
    login("boss@example.com")

    assert b"Pending (1)" in client.get("/employer/applications").data
    assert _titles(client.get("/employer/applications?status=shortlisted").data) == [
        "Sam Shortlisted"
    ]
    assert (
        len(_titles(client.get("/employer/applications?status=bogus").data)) == 2
    )  # unknown filter is ignored


def test_filter_by_listing_and_by_name(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    first, second = make_listing(employer, title="First Role"), make_listing(
        employer, title="Second Role"
    )
    make_application(first, student_name="Alice A")
    make_application(second, student_name="Bob B")
    login("boss@example.com")
    focused = client.get(f"/employer/applications?kind=jobs&listing={second.id}").data

    assert (
        _titles(focused) == ["Bob B"]
        and b"Showing applicants for" in focused
        and b"Second Role" in focused
    )
    assert _titles(client.get("/employer/applications?q=alice").data) == ["Alice A"]


def test_a_listing_filter_for_someone_elses_listing_shows_nothing(
    client, login, make_user, make_listing, make_application
):
    _employer(make_user)
    other = _employer(make_user, "rival@example.com")
    theirs = make_listing(other)
    make_application(theirs, student_name="Zed Other")
    login("boss@example.com")
    page = client.get(f"/employer/applications?kind=jobs&listing={theirs.id}").data

    assert b"Zed Other" not in page and b"Showing applicants for" not in page


def test_applicant_list_paginates(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    job = make_listing(employer)
    for index in range(12):
        make_application(job, student_name=f"Student {index:02d}")
    login("boss@example.com")

    assert len(_titles(client.get("/employer/applications").data)) == 10
    assert len(_titles(client.get("/employer/applications?page=2").data)) == 2
    assert client.get("/employer/applications?page=abc").status_code == 200


def test_detail_page_shows_everything_an_employer_needs(
    client, login, make_user, make_listing, make_application, make_skills
):
    employer = _employer(make_user)
    job = make_listing(employer, title="Backend Role")
    application = make_application(
        job,
        student_name="Sara Student",
        student_email="sara@example.com",
        phone="0300 1234567",
        university="FAST University",
        degree="BS Computer Science",
        interests="web, data",
        experience="Summer internship",
        preferred_field="Technology",
    )
    profile = application.student_profile
    skills = make_skills()
    upsert_skill(profile, skills["Python"], 4)
    upsert_skill(profile, skills["Teamwork"], 3)
    db.session.add(
        Education(
            student_profile_id=profile.id,
            institution="FAST University",
            degree="BSCS",
            start_year=2022,
            end_year=2026,
        )
    )
    application.cv_filename, application.cv_original_name = "abc.pdf", "Sara_CV.pdf"
    db.session.commit()
    login("boss@example.com")
    page = client.get(f"/employer/applications/{application.id}").data.decode()

    for expected in (
        "Sara Student",
        "sara@example.com",
        "0300 1234567",
        "FAST University",
        "BS Computer Science",
        "web",
        "data",
        "Summer internship",
        "Python · Advanced",
        "Teamwork · Intermediate",
        "BSCS",
        "2022 to 2026",
        "Please consider me.",
        "Backend Role",
        "Download CV (Sara_CV.pdf)",
        "shared with you because this student applied",
    ):
        assert expected in page, expected


def test_student_supplied_text_is_escaped_on_the_review_page(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    application = make_application(
        make_listing(employer),
        student_name="<script>alert(1)</script>",
        university="<img src=x onerror=alert(1)>",
        experience="<b>bold</b>",
    )
    application.cover_note = "<script>steal()</script>"
    db.session.commit()
    login("boss@example.com")
    pages = (
        client.get(f"/employer/applications/{application.id}").data
        + client.get("/employer/applications").data
    )

    for raw in (
        b"<script>alert(1)</script>",
        b"<img src=x",
        b"<b>bold</b>",
        b"<script>steal()</script>",
    ):
        assert raw not in pages


@pytest.mark.parametrize(
    ("steps", "final"),
    [
        (["shortlisted", "interview", "accepted"], "accepted"),
        (["rejected"], "rejected"),
        (["shortlisted", "rejected"], "rejected"),
    ],
)
def test_employer_moves_an_application_through_the_workflow(
    client, login, make_user, make_listing, make_application, steps, final
):
    employer = _employer(make_user)
    application = make_application(make_listing(employer))
    student_user_id = application.student_profile.user_id
    login("boss@example.com")

    for step in steps:
        response = client.post(
            f"/employer/applications/{application.id}/status", data={"status": step}
        )
        assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(Application, application.id).status == final
    assert Notification.query.filter_by(user_id=student_user_id).count() == len(steps)


def test_only_valid_next_actions_are_offered(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    pending = make_application(make_listing(employer))
    login("boss@example.com")
    page = client.get(f"/employer/applications/{pending.id}").data.decode()

    assert "Shortlist" in page and "Reject" in page
    assert "Invite to interview" not in page and ">Accept<" not in page
    client.post(
        f"/employer/applications/{pending.id}/status", data={"status": "rejected"}
    )
    done = client.get(f"/employer/applications/{pending.id}").data.decode()
    assert "can no longer be changed" in done and "Shortlist" not in done


def test_invalid_status_changes_are_refused_with_a_message(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    application = make_application(make_listing(employer))
    login("boss@example.com")

    for bad in ("accepted", "interview", "pending", "hacked", ""):
        response = client.post(
            f"/employer/applications/{application.id}/status",
            data={"status": bad},
            follow_redirects=True,
        )
        assert b"cannot be changed" in response.data
    db.session.expire_all()
    assert (
        db.session.get(Application, application.id).status == "pending"
        and Notification.query.count() == 0
    )


def test_student_sees_the_new_status_and_a_notification(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    application = make_application(
        make_listing(employer, title="QA Analyst"), student_email="stu@example.com"
    )
    login("boss@example.com")
    client.post(
        f"/employer/applications/{application.id}/status",
        data={"status": "shortlisted"},
    )
    client.post("/auth/logout")
    login("stu@example.com")

    page = client.get("/student/applications").data.decode()
    assert "Shortlisted" in page and "Pending" not in page
    notes = client.get("/notifications/").data.decode()
    assert "QA Analyst" in notes and "has been shortlisted" in notes
    assert (
        'text-bg-primary ms-1">1</span>'
        in client.get("/student/dashboard").data.decode()
    )


def test_unverified_employers_can_look_but_not_change(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user, verified=False)
    application = make_application(make_listing(employer))
    login("boss@example.com")

    detail = client.get(f"/employer/applications/{application.id}")
    assert (
        detail.status_code == 200
        and b"must be verified before you can change statuses" in detail.data
    )
    response = client.post(
        f"/employer/applications/{application.id}/status",
        data={"status": "shortlisted"},
    )
    assert response.status_code == 302 and response.headers["Location"].endswith(
        "/employer/dashboard"
    )
    db.session.expire_all()
    assert db.session.get(Application, application.id).status == "pending"


def test_closed_listings_can_still_be_reviewed(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    job = make_listing(employer, is_active=False)
    application = make_application(job)
    login("boss@example.com")

    assert client.get(f"/employer/applications/{application.id}").status_code == 200
    assert (
        client.post(
            f"/employer/applications/{application.id}/status",
            data={"status": "rejected"},
        ).status_code
        == 302
    )


def test_applicant_photo_is_served_only_to_the_employer_they_applied_to(
    client, login, make_user, make_listing, make_application, image_bytes, app
):
    from app.utils.uploads import save_profile_photo
    from werkzeug.datastructures import FileStorage

    mine = _employer(make_user)
    _employer(make_user, "rival@example.com")
    application = make_application(make_listing(mine))
    application.student_profile.photo_path = save_profile_photo(
        FileStorage(stream=io.BytesIO(image_bytes()), filename="p.png"),
        app.config["UPLOAD_FOLDER"],
    )
    db.session.commit()
    no_photo = make_application(make_listing(mine), student_name="No Photo")

    login("boss@example.com")
    photo = client.get(f"/employer/applications/{application.id}/photo")
    assert photo.status_code == 200 and photo.mimetype == "image/jpeg"
    assert client.get(f"/employer/applications/{no_photo.id}/photo").status_code == 404
    client.post("/auth/logout")
    login("rival@example.com")
    assert (
        client.get(f"/employer/applications/{application.id}/photo").status_code == 404
    )


def test_dashboard_shows_review_counts_and_recent_applicants(
    client, login, make_user, make_listing, make_application
):
    employer = _employer(make_user)
    job = make_listing(employer)
    for status in ("pending", "pending", "shortlisted", "interview"):
        make_application(job, status=status, student_name=f"{status.title()} Person")
    login("boss@example.com")
    page = client.get("/employer/dashboard").data.decode()

    values = re.findall(r"stat-value[^>]*>([^<]+)<", page)
    assert values[:4] == ["Verified", "1", "0", "4"] and values[4:7] == ["2", "1", "1"]
    assert "Recent applicants" in page and "Interview Person" in page


def test_detail_for_an_unknown_application_is_404(client, login, make_user):
    _employer(make_user)
    login("boss@example.com")

    assert client.get("/employer/applications/99999").status_code == 404
    assert (
        client.post(
            "/employer/applications/99999/status", data={"status": "rejected"}
        ).status_code
        == 404
    )
