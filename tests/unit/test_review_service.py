import pytest

from app.constants import APPLICATION_STATUSES, STATUS_TRANSITIONS
from app.extensions import db
from app.models import EmployerProfile, Notification
from app.services import review


def _profile(make_user, email="boss@example.com"):
    user_id = make_user(email, role="employer")
    return user_id, EmployerProfile.query.filter_by(user_id=user_id).one()


def test_transition_table_covers_every_status_and_only_known_ones():
    assert set(STATUS_TRANSITIONS) == set(APPLICATION_STATUSES)
    for targets in STATUS_TRANSITIONS.values():
        assert set(targets) <= set(APPLICATION_STATUSES)
    assert STATUS_TRANSITIONS["accepted"] == () and STATUS_TRANSITIONS["rejected"] == ()


def test_the_happy_path_and_rejection_are_allowed():
    path = ["pending", "shortlisted", "interview", "accepted"]
    for current, nxt in zip(path, path[1:]):
        assert nxt in STATUS_TRANSITIONS[current]
    for current in ("pending", "shortlisted", "interview"):
        assert "rejected" in STATUS_TRANSITIONS[current]


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("pending", "accepted"),
        ("pending", "interview"),
        ("shortlisted", "pending"),
        ("accepted", "rejected"),
        ("rejected", "shortlisted"),
        ("accepted", "pending"),
        ("pending", "pending"),
        ("pending", "hacked"),
        ("pending", ""),
    ],
)
def test_forbidden_changes_raise_and_change_nothing(
    make_user, make_listing, make_application, current, target
):
    employer_id, _ = _profile(make_user)
    application = make_application(make_listing(employer_id), status=current)

    with pytest.raises(review.StatusError):
        review.change_status(application, target)

    assert application.status == current and Notification.query.count() == 0


def test_valid_change_updates_status_and_notifies_the_student(
    make_user, make_listing, make_application
):
    employer_id, _ = _profile(make_user)
    application = make_application(make_listing(employer_id, title="QA Analyst"))
    student_user_id = application.student_profile.user_id

    review.change_status(application, "shortlisted")

    assert application.status == "shortlisted"
    note = Notification.query.filter_by(user_id=student_user_id).one()
    assert (
        "QA Analyst" in note.message
        and "Test Company" in note.message
        and "shortlisted" in note.message
    )
    assert note.link == "/student/applications" and note.is_read is False


def test_rejection_message_is_kind_but_clear(make_user, make_listing, make_application):
    employer_id, _ = _profile(make_user)
    application = make_application(make_listing(employer_id))
    review.change_status(application, "rejected")

    assert "was not successful this time" in Notification.query.one().message


def test_only_own_applications_are_visible(make_user, make_listing, make_application):
    mine_id, mine = _profile(make_user, "mine@example.com")
    other_id, other = _profile(make_user, "other@example.com")
    a_mine = make_application(make_listing(mine_id), student_name="Mine")
    make_application(
        make_listing(mine_id, "internships"), "internships", student_name="Mine Intern"
    )
    a_other = make_application(make_listing(other_id), student_name="Other")

    names = {
        a.student_profile.user.name for a in review.own_applications_query(mine).all()
    }
    assert names == {"Mine", "Mine Intern"}
    assert review.get_owned_application(mine, a_mine.id) is not None
    assert review.get_owned_application(mine, a_other.id) is None
    assert review.get_owned_application(other, a_mine.id) is None


def test_status_counts_and_filters(make_user, make_listing, make_application):
    employer_id, profile = _profile(make_user)
    job = make_listing(employer_id)
    for status in ("pending", "pending", "shortlisted", "rejected"):
        make_application(job, status=status)

    assert review.status_counts(profile) == {
        "pending": 2,
        "shortlisted": 1,
        "interview": 0,
        "accepted": 0,
        "rejected": 1,
    }
    assert len(review.search_applications(profile, status="pending").items) == 2
    assert (
        len(review.search_applications(profile, status="nonsense").items) == 4
    )  # unknown filter is ignored


def test_search_by_name_treats_wildcards_literally(
    make_user, make_listing, make_application
):
    employer_id, profile = _profile(make_user)
    job = make_listing(employer_id)
    make_application(job, student_name="Alice Smith")
    make_application(job, student_name="Bob Jones")

    assert [
        a.student_profile.user.name
        for a in review.search_applications(profile, q="alice").items
    ] == ["Alice Smith"]
    assert review.search_applications(profile, q="%").items == []
    assert review.search_applications(profile, q="_").items == []


def test_listing_filter_only_matches_that_listing(
    make_user, make_listing, make_application
):
    employer_id, profile = _profile(make_user)
    job = make_listing(employer_id)  # job id 1
    other_job = make_listing(employer_id, title="Other")  # job id 2
    internship = make_listing(employer_id, "internships")  # internship id 1
    make_application(job)
    make_application(other_job)
    make_application(internship, "internships")

    assert [
        a.job_id
        for a in review.search_applications(
            profile, kind="jobs", listing_id=other_job.id
        ).items
    ] == [other_job.id]
    assert [
        a.internship_id
        for a in review.search_applications(
            profile, kind="internships", listing_id=internship.id
        ).items
    ] == [internship.id]
    # job id 2 does not exist as an internship id, so the other kind must not leak it
    assert other_job.id != internship.id
    assert (
        review.search_applications(
            profile, kind="internships", listing_id=other_job.id
        ).items
        == []
    )


def test_pagination_is_ten_per_page_newest_first(
    make_user, make_listing, make_application
):
    employer_id, profile = _profile(make_user)
    job = make_listing(employer_id)
    for index in range(12):
        make_application(job, student_name=f"Student {index:02d}")
    first = review.search_applications(profile, page=1)
    second = review.search_applications(profile, page=2)

    assert len(first.items) == 10 and len(second.items) == 2 and first.pages == 2
    assert first.items[0].student_profile.user.name == "Student 11"
    assert review.search_applications(profile, page=-5).page == 1


def test_applicant_summary_contains_profile_education_and_skills(
    make_user, make_listing, make_application, make_skills
):
    from app.models import Education
    from app.services.profile import upsert_skill

    employer_id, _ = _profile(make_user)
    application = make_application(
        make_listing(employer_id), university="FAST", interests="web, data"
    )
    profile = application.student_profile
    skills = make_skills()
    upsert_skill(profile, skills["Python"], 4)
    upsert_skill(profile, skills["Teamwork"], 3)
    db.session.add(
        Education(
            student_profile_id=profile.id,
            institution="FAST",
            degree="BSCS",
            end_year=2026,
        )
    )
    db.session.commit()
    summary = review.applicant_summary(application)

    assert summary["interests"] == ["web", "data"]
    assert [skill.name for _, skill in summary["skills"]["technical"]] == ["Python"]
    assert [skill.name for _, skill in summary["skills"]["soft"]] == ["Teamwork"]
    assert summary["education"][0].degree == "BSCS"
