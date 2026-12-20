"""Unit tests for the rule-based engine. Expected values are calculated by hand in the comments."""

from types import SimpleNamespace

import pytest

from app.services.recommendation import (
    DEFAULT_WEIGHTS,
    CareerData,
    Requirement,
    StudentData,
    degree_relevance,
    match_interests,
    normalise_weights,
    rank_careers,
    score_career,
    suggest_courses,
)


def req(skill_id, name, kind="technical", weight=1.0, level=3):
    return Requirement(skill_id, name, kind, weight, level)


DATA_ANALYST = CareerData(
    id=1,
    title="Data Analyst",
    category="Data",
    description="Sample data: Turn data into insight.",
    requirements=(
        req(1, "Python", weight=2.0),
        req(2, "SQL", weight=1.0),
        req(3, "Teamwork", "soft"),
        req(4, "Communication", "soft"),
    ),
)


def test_score_matches_the_hand_calculation():
    # Student: Python 3/3, SQL 1/3 (one third credit), Teamwork 3/3, no Communication.
    student = StudentData(
        skills={1: 3, 2: 1, 3: 3},
        interests=("data",),
        degree_text="BS Computer Science",
        preferred_field="Data",
    )
    result = score_career(student, DATA_ANALYST, DEFAULT_WEIGHTS)

    # skill_match = (2*1 + 1*(1/3)) / 3 = 0.77778     soft = (1*1 + 1*0) / 2 = 0.5
    # interest = 1 match / min(1, 3) = 1.0            degree = strong = 1.0     preferred = 1.0
    # percent = 100 * (0.50*0.77778 + 0.20*1 + 0.15*1 + 0.10*0.5 + 0.05*1) = 83.889
    c = result.components
    assert c["skill_match"]["score"] == pytest.approx(0.77778, abs=1e-4)
    assert c["soft_skill_match"]["score"] == 0.5
    assert c["interest_match"]["score"] == 1.0
    assert c["degree_relevance"]["score"] == 1.0
    assert c["preferred_field_match"]["score"] == 1.0
    assert result.percent == 83.9
    assert sum(x["points"] for x in c.values()) == pytest.approx(83.889, abs=1e-3)


def test_empty_student_scores_zero_and_perfect_student_scores_100():
    assert (
        score_career(StudentData(skills={}), DATA_ANALYST, DEFAULT_WEIGHTS).percent
        == 0.0
    )
    perfect = StudentData(
        skills={1: 5, 2: 5, 3: 5, 4: 5},
        interests=("data",),
        degree_text="Data Science",
        preferred_field="Data",
    )
    assert score_career(perfect, DATA_ANALYST, DEFAULT_WEIGHTS).percent == 100.0


def test_skill_credit_is_proportional_and_capped():
    higher = score_career(
        StudentData(skills={1: 5, 2: 5}), DATA_ANALYST, DEFAULT_WEIGHTS
    )
    half = score_career(StudentData(skills={1: 3, 2: 0}), DATA_ANALYST, DEFAULT_WEIGHTS)

    assert (
        higher.components["skill_match"]["score"] == 1.0
    )  # level 5 does not give more than full credit
    assert half.components["skill_match"]["score"] == pytest.approx(
        2 / 3
    )  # only Python (weight 2 of 3)


def test_skills_are_split_into_met_improve_and_missing():
    result = score_career(
        StudentData(skills={1: 4, 2: 1}), DATA_ANALYST, DEFAULT_WEIGHTS
    )

    assert [s.name for s in result.meets] == ["Python"]
    assert [s.name for s in result.improve] == ["SQL"]
    assert sorted(s.name for s in result.missing) == ["Communication", "Teamwork"]


def test_interest_score_counts_at_most_three_interests():
    career = CareerData(
        2,
        "Web Developer",
        "Technology",
        "",
        (req(9, "HTML"), req(10, "CSS"), req(11, "JavaScript")),
    )
    three_of_five = StudentData(
        skills={}, interests=("web", "html", "css", "cooking", "football")
    )
    one_of_five = StudentData(
        skills={}, interests=("web", "cooking", "football", "chess", "art")
    )

    assert (
        score_career(three_of_five, career, DEFAULT_WEIGHTS).components[
            "interest_match"
        ]["score"]
        == 1.0
    )
    assert score_career(one_of_five, career, DEFAULT_WEIGHTS).components[
        "interest_match"
    ]["score"] == pytest.approx(1 / 3)
    assert (
        score_career(StudentData(skills={}), career, DEFAULT_WEIGHTS).components[
            "interest_match"
        ]["score"]
        == 0.0
    )


def test_interest_matching_rules():
    assert match_interests(
        ["web"], CareerData(1, "Web Developer", "Technology", "", ())
    ) == ["web"]
    assert match_interests(["cooking"], DATA_ANALYST) == []
    assert match_interests(
        ["machine learning"],
        CareerData(1, "AI/ML Engineer", "Data", "", (req(1, "Machine Learning"),)),
    ) == ["machine learning"]
    # The "Sample data:" label in seeded descriptions must not count as a keyword.
    no_data_words = CareerData(
        3,
        "Software Developer",
        "Technology",
        "Sample data: Build apps.",
        (req(1, "Java"),),
    )
    assert match_interests(["data", "sample"], no_data_words) == []


@pytest.mark.parametrize(
    ("degree", "category", "expected"),
    [
        ("BS Computer Science", "Technology", (1.0, "strong")),
        ("BS Mechanical Engineering", "Technology", (0.5, "related")),
        ("BA History", "Technology", (0.0, "none")),
        ("BBA Marketing", "Marketing", (1.0, "strong")),
        ("Commerce", "Business", (1.0, "strong")),
        ("", "Technology", (0.0, "none")),
        ("Whatever", "Unknown Category", (0.0, "none")),
        ("Softwarelessness", "Technology", (0.0, "none")),  # whole words only
    ],
)
def test_degree_relevance_rules(degree, category, expected):
    assert degree_relevance(degree, category) == expected


def test_preferred_field_must_equal_the_category():
    match = score_career(
        StudentData(skills={}, preferred_field="Data"), DATA_ANALYST, DEFAULT_WEIGHTS
    )
    other = score_career(
        StudentData(skills={}, preferred_field="Design"), DATA_ANALYST, DEFAULT_WEIGHTS
    )

    assert (
        match.components["preferred_field_match"]["score"] == 1.0
        and match.percent == 5.0
    )
    assert other.components["preferred_field_match"]["score"] == 0.0


def test_weights_are_normalised_and_fall_back_to_defaults():
    assert sum(
        normalise_weights(
            {
                "skill_match": 2,
                "interest_match": 1,
                "degree_relevance": 1,
                "soft_skill_match": 0,
                "preferred_field_match": 0,
            }
        ).values()
    ) == pytest.approx(1.0)
    assert normalise_weights({}) == pytest.approx(DEFAULT_WEIGHTS)
    assert normalise_weights(None) == pytest.approx(DEFAULT_WEIGHTS)
    assert normalise_weights(dict.fromkeys(DEFAULT_WEIGHTS, 0)) == pytest.approx(
        DEFAULT_WEIGHTS
    )


def test_changing_the_weights_changes_the_ranking():
    skilled = CareerData(1, "Skill Heavy", "Data", "", (req(1, "Python"),))
    interesting = CareerData(2, "Gardening Expert", "Other", "", (req(2, "Soil"),))
    student = StudentData(skills={1: 3}, interests=("gardening",))

    skills_first = {
        **DEFAULT_WEIGHTS,
        "skill_match": 0.9,
        "interest_match": 0.1,
        "degree_relevance": 0,
        "soft_skill_match": 0,
        "preferred_field_match": 0,
    }
    interests_first = {
        **DEFAULT_WEIGHTS,
        "skill_match": 0.1,
        "interest_match": 0.9,
        "degree_relevance": 0,
        "soft_skill_match": 0,
        "preferred_field_match": 0,
    }

    assert (
        rank_careers(student, [skilled, interesting], skills_first)[0].career.title
        == "Skill Heavy"
    )
    assert (
        rank_careers(student, [skilled, interesting], interests_first)[0].career.title
        == "Gardening Expert"
    )


def test_ranking_is_by_percent_then_title():
    a = CareerData(1, "Alpha", "Data", "", (req(1, "X"),))
    b = CareerData(2, "Beta", "Data", "", (req(1, "X"),))
    ranked = rank_careers(StudentData(skills={1: 3}), [b, a], DEFAULT_WEIGHTS)

    assert [r.career.title for r in ranked] == ["Alpha", "Beta"]


def test_explanation_is_honest_about_missing_profile_data():
    text = score_career(
        StudentData(skills={}), DATA_ANALYST, DEFAULT_WEIGHTS
    ).explanation

    assert "You meet 0 of the 2 technical skills" in text
    assert "Add interests" in text and "Add your degree" in text


def test_course_suggestions_target_the_biggest_gaps():
    courses = [
        SimpleNamespace(id=1, title="Sample: Kaggle Learn Pandas", category="Data"),
        SimpleNamespace(id=2, title="Sample: Python for Beginners", category="Python"),
        SimpleNamespace(id=3, title="Sample: Statistics", category="Data"),
        SimpleNamespace(id=4, title="Sample: CS50", category="Computer Science"),
        SimpleNamespace(id=5, title="Sample: Cloud", category="Cloud"),
    ]
    career = CareerData(
        1,
        "Data Analyst",
        "Data",
        "",
        (req(1, "Pandas", weight=2.0), req(2, "Python", weight=1.0)),
    )
    result = score_career(StudentData(skills={}), career, DEFAULT_WEIGHTS)
    picked = suggest_courses(result, courses)

    assert (
        picked[0]["course"].id == 1 and picked[0]["reason"] == "Helps with Pandas"
    )  # title match wins
    assert picked[1]["course"].id == 2
    assert len({p["course"].id for p in picked}) == len(picked) <= 3


def test_courses_fall_back_to_the_career_category_and_skip_soft_gaps():
    courses = [
        SimpleNamespace(id=1, title="Sample: Intro to Design", category="Design")
    ]
    career = CareerData(
        1, "UI/UX Designer", "Design", "", (req(1, "Creativity", "soft"),)
    )
    picked = suggest_courses(
        score_career(StudentData(skills={}), career, DEFAULT_WEIGHTS), courses
    )

    assert [p["course"].id for p in picked] == [1]
    assert picked[0]["reason"] == "Useful background for Design careers"


def test_course_title_matching_uses_whole_words():
    courses = [
        SimpleNamespace(
            id=1, title="Sample: JavaScript Algorithms", category="JavaScript"
        ),
        SimpleNamespace(
            id=2, title="Sample: Introduction to GitHub", category="Version Control"
        ),
    ]
    java = CareerData(1, "Java Developer", "Technology", "", (req(1, "Java"),))
    git = CareerData(2, "Engineer", "Technology", "", (req(2, "Git"),))

    from_java = suggest_courses(
        score_career(StudentData(skills={}), java, DEFAULT_WEIGHTS), [courses[0]]
    )
    from_git = suggest_courses(
        score_career(StudentData(skills={}), git, DEFAULT_WEIGHTS), courses
    )

    assert "Helps with Java" not in [
        p["reason"] for p in from_java
    ]  # "JavaScript" is not "Java"
    assert from_git[0]["course"].id == 2 and from_git[0]["reason"] == "Helps with Git"
