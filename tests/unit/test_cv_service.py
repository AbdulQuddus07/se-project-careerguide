import pytest

from app.extensions import db
from app.models import Education, Resume, StudentProfile
from app.services import cv
from app.services.profile import upsert_skill


def _profile(make_user, email="cv@example.com", name="Sara Khan", **fields):
    user_id = make_user(email, name=name)
    profile = StudentProfile.query.filter_by(user_id=user_id).one()
    for key, value in fields.items():
        setattr(profile, key, value)
    db.session.commit()
    return profile


def test_one_resume_is_created_and_reused(make_user):
    profile = _profile(make_user)
    first = cv.get_or_create_resume(profile)
    second = cv.get_or_create_resume(profile)

    assert (
        first.id == second.id and Resume.query.count() == 1 and first.title == "My CV"
    )
    assert cv.get_resume(_profile(make_user, "other@example.com")) is None


def test_contact_details_and_skills_come_from_the_account_and_profile(
    make_user, make_skills
):
    profile = _profile(make_user, phone="0300 1234567")
    skills = make_skills()
    upsert_skill(profile, skills["Python"], 4)
    upsert_skill(profile, skills["SQL"], 2)
    upsert_skill(profile, skills["Teamwork"], 3)
    data = cv.build_cv_data(profile.user, profile, None)

    assert (data.name, data.email, data.phone) == (
        "Sara Khan",
        "cv@example.com",
        "0300 1234567",
    )
    assert data.technical_skills == ["Python (Advanced)", "SQL (Basic)"]
    assert data.soft_skills == ["Teamwork (Intermediate)"]
    assert data.education == [] and data.summary == ""


def test_sections_are_formatted_for_display(make_user):
    profile = _profile(make_user)
    resume = cv.get_or_create_resume(profile)
    resume.summary = "Keen learner."
    cv.add_item(
        resume,
        "education",
        {"institution": "FAST", "degree": "BSCS", "start_year": 2022, "end_year": 2026},
    )
    cv.add_item(
        resume,
        "education",
        {
            "institution": "College",
            "degree": "FSc",
            "start_year": 2020,
            "end_year": None,
        },
    )
    cv.add_item(
        resume,
        "experience",
        {
            "organization": "Acme",
            "position": "Intern",
            "start_date": "Jun 2025",
            "end_date": "Aug 2025",
            "description": "Built things",
        },
    )
    cv.add_item(
        resume,
        "projects",
        {"name": "CareerGuide", "description": "App", "link": "https://example.com"},
    )
    cv.add_item(
        resume,
        "certifications",
        {"name": "Data Analytics", "issuer": "Google", "year": 2025},
    )
    data = cv.build_cv_data(profile.user, profile, cv.get_resume(profile))

    assert data.summary == "Keen learner."
    assert [e["years"] for e in data.education] == [
        "2022 - 2026",
        "2020 - present",
    ] or [e["years"] for e in data.education] == ["2020 - present", "2022 - 2026"]
    assert (
        data.experience[0]["years"] == "Jun 2025 - Aug 2025"
        and data.experience[0]["title"] == "Intern"
    )
    assert data.projects[0]["link"] == "https://example.com"
    assert data.certifications[0] == {
        "id": data.certifications[0]["id"],
        "title": "Data Analytics",
        "place": "Google",
        "years": "2025",
    }


def test_has_content_only_when_something_is_filled_in(make_user, make_skills):
    profile = _profile(make_user)
    assert cv.build_cv_data(profile.user, profile, None).has_content is False
    resume = cv.get_or_create_resume(profile)
    assert cv.build_cv_data(profile.user, profile, resume).has_content is False
    upsert_skill(profile, make_skills()["Python"], 3)
    assert cv.build_cv_data(profile.user, profile, resume).has_content is True


def test_each_section_is_limited_to_ten_entries(make_user):
    resume = cv.get_or_create_resume(_profile(make_user))
    for index in range(cv.SECTION_LIMIT):
        cv.add_item(resume, "certifications", {"name": f"Cert {index}"})

    with pytest.raises(cv.CvError, match="up to 10"):
        cv.add_item(resume, "certifications", {"name": "One too many"})
    cv.add_item(resume, "projects", {"name": "Other sections are separate"})


def test_items_are_only_found_through_their_own_cv(make_user):
    mine = cv.get_or_create_resume(_profile(make_user, "a@example.com"))
    theirs = cv.get_or_create_resume(_profile(make_user, "b@example.com"))
    item = cv.add_item(mine, "projects", {"name": "Mine"})

    assert cv.get_item(mine, "projects", item.id).name == "Mine"
    assert cv.get_item(theirs, "projects", item.id) is None
    assert (
        cv.get_item(mine, "education", item.id) is None
    )  # ids of different sections are not interchangeable


def test_education_import_copies_once_and_includes_the_field_of_study(make_user):
    profile = _profile(make_user)
    resume = cv.get_or_create_resume(profile)
    db.session.add_all(
        [
            Education(
                student_profile_id=profile.id,
                institution="FAST",
                degree="BS",
                field_of_study="Computer Science",
                start_year=2022,
                end_year=2026,
            ),
            Education(
                student_profile_id=profile.id, institution="College", degree="FSc"
            ),
        ]
    )
    db.session.commit()

    assert cv.import_profile_education(resume, profile) == 2
    assert cv.import_profile_education(resume, profile) == 0  # nothing duplicated
    degrees = {e.degree for e in resume.education}
    assert degrees == {"BS, Computer Science", "FSc"}


def test_education_import_respects_the_limit(make_user):
    profile = _profile(make_user)
    resume = cv.get_or_create_resume(profile)
    for index in range(cv.SECTION_LIMIT + 3):
        db.session.add(
            Education(
                student_profile_id=profile.id, institution=f"School {index}", degree="X"
            )
        )
    db.session.commit()

    assert cv.import_profile_education(resume, profile) == cv.SECTION_LIMIT


def test_checklist_reflects_what_is_present(make_user, make_skills):
    profile = _profile(make_user, phone="0300")
    resume = cv.get_or_create_resume(profile)
    empty = dict(cv.checklist(cv.build_cv_data(profile.user, profile, resume)))
    assert [label for label, done in empty.items() if done] == [
        "Phone number (add it on your profile)"
    ]

    resume.summary = "Objective"
    cv.add_item(resume, "education", {"institution": "A", "degree": "B"})
    cv.add_item(resume, "projects", {"name": "P"})
    skills = make_skills()
    for name in ("Python", "SQL", "HTML", "Teamwork"):
        upsert_skill(profile, skills[name], 3)
    assert all(
        dict(cv.checklist(cv.build_cv_data(profile.user, profile, resume))).values()
    )


def test_deleting_a_resume_removes_its_entries(make_user):
    from app.models import ResumeProject

    resume = cv.get_or_create_resume(_profile(make_user))
    cv.add_item(resume, "projects", {"name": "P"})
    db.session.delete(resume)
    db.session.commit()

    assert ResumeProject.query.count() == 0
