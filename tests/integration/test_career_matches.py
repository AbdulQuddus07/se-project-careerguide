import re

from app.extensions import db
from app.models import (
    CareerPath,
    CareerRecommendation,
    Skill,
    StudentProfile,
    StudentSkill,
)

RULE_NOTE = b"rule-based scoring algorithm"


def _data_student(make_user, email="data@example.com", skills=None):
    """A student with a data-science profile, using the real seeded skills."""
    user_id = make_user(email)
    profile = StudentProfile.query.filter_by(user_id=user_id).one()
    profile.degree, profile.interests, profile.preferred_field = (
        "BS Data Science",
        "data, statistics",
        "Data",
    )
    for name, level in (
        skills
        or {"Python": 4, "SQL": 4, "Excel": 3, "Statistics": 3, "Communication": 4}
    ).items():
        skill = Skill.query.filter_by(name=name).one()
        db.session.add(
            StudentSkill(
                student_profile_id=profile.id, skill_id=skill.id, proficiency=level
            )
        )
    db.session.commit()
    return profile


def test_page_explains_that_matching_is_rule_based(seeded, client, login, make_user):
    make_user("any@example.com")
    login("any@example.com")
    page = client.get("/student/careers").data

    assert RULE_NOTE in page and b"not a machine-learning model" in page
    assert b"sample data" in page.lower()


def test_student_without_skills_is_told_to_add_some(seeded, client, login, make_user):
    make_user("none@example.com")
    login("none@example.com")
    page = client.get("/student/careers").data

    assert b"You have not added any skills yet" in page
    assert (
        CareerRecommendation.query.filter(
            CareerRecommendation.match_percentage > 0
        ).count()
        == 0
    )


def test_data_student_gets_data_analyst_first_and_all_careers_are_listed(
    seeded, client, login, make_user
):
    _data_student(make_user)
    login("data@example.com")
    page = client.get("/student/careers").data.decode()

    titles = re.findall(r'<h2 class="h5 mb-0"><a [^>]*>([^<]+)</a>', page)
    assert titles[0] == "Data Analyst"
    assert len(titles) == CareerPath.query.count() == 13
    assert "#1 · Data" in page


def test_results_are_saved_and_replaced_not_duplicated(
    seeded, client, login, make_user
):
    profile = _data_student(make_user)
    login("data@example.com")
    client.get("/student/careers")
    client.get("/student/careers")
    rows = CareerRecommendation.query.filter_by(student_profile_id=profile.id).all()

    assert len(rows) == CareerPath.query.count()
    top = max(rows, key=lambda r: r.match_percentage)
    assert db.session.get(CareerPath, top.career_path_id).title == "Data Analyst"
    assert "Python" in top.matched_skills and top.explanation


def test_saved_results_belong_to_the_student_only(seeded, client, login, make_user):
    mine = _data_student(make_user, "mine@example.com")
    other_id = make_user("other@example.com")
    login("mine@example.com")
    client.get("/student/careers")

    other = StudentProfile.query.filter_by(user_id=other_id).one()
    assert (
        CareerRecommendation.query.filter_by(student_profile_id=other.id).count() == 0
    )
    assert (
        CareerRecommendation.query.filter_by(student_profile_id=mine.id).count() == 13
    )


def test_detail_page_shows_breakdown_gaps_and_courses(seeded, client, login, make_user):
    _data_student(make_user)
    login("data@example.com")
    career = CareerPath.query.filter_by(title="Data Analyst").one()
    page = client.get(f"/student/careers/{career.id}").data.decode()

    assert "Score breakdown" in page and "Technical skills" in page
    assert "Why this score" in page and "You meet" in page
    assert "You meet these" in page and "Missing" in page
    assert "Learning recommendations" in page
    assert (
        'rel="noopener noreferrer"' in page
        and "Content and access are provided by each provider" in page
    )
    assert "sample figures" in page


def test_detail_page_rejects_unknown_careers(seeded, client, login, make_user):
    make_user("x@example.com")
    login("x@example.com")

    assert client.get("/student/careers/99999").status_code == 404


def test_dashboard_lists_top_matches_only_when_skills_exist(
    seeded, client, login, make_user
):
    make_user("empty@example.com")
    login("empty@example.com")
    assert (
        b"Add technical skills to see your matches"
        in client.get("/student/dashboard").data
    )
    client.post("/auth/logout")

    _data_student(make_user)
    login("data@example.com")
    page = client.get("/student/dashboard").data.decode()
    assert "Top career matches" in page and "Data Analyst" in page


def test_matching_interests_are_escaped(seeded, client, login, make_user):
    profile = _data_student(make_user)
    profile.interests = "<b>web</b>, <script>alert(1)</script>"
    db.session.commit()
    login("data@example.com")
    career = CareerPath.query.filter_by(title="Web Developer").one()
    page = client.get(f"/student/careers/{career.id}").data

    assert b"<script>alert(1)</script>" not in page and b"<b>web</b>" not in page


def test_changing_the_profile_changes_the_next_calculation(
    seeded, client, login, make_user
):
    profile = _data_student(make_user)
    login("data@example.com")
    before = client.get("/student/careers").data.decode()
    profile.preferred_field = "Design"
    profile.interests = "design"
    profile.degree = "BA Fine Arts"
    db.session.commit()
    after = client.get("/student/careers").data.decode()

    assert re.search(r"#1 · Data", before) and not re.search(r"#1 · Data", after)
