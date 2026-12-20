import json
from pathlib import Path

from app.extensions import db
from app.models import (
    CareerCategory,
    CareerPath,
    CareerPathSkill,
    Course,
    EmployerProfile,
    Internship,
    Job,
    Skill,
    User,
)
from seed import seed


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_seeded_skills_and_career_requirements_are_complete_and_idempotent(app):
    seed(app)
    seed(app)

    skills = db.session.execute(db.select(Skill)).scalars().all()
    skill_by_id = {skill.id: skill for skill in skills}

    assert len(skills) >= 40
    assert all(skill.category in {"technical", "soft"} for skill in skills)
    assert all(skill.is_sample_data for skill in skills)
    assert sum(skill.category == "technical" for skill in skills) >= 40

    skill_names = {skill.name for skill in skills}
    expected_soft_skills = {
        "Communication",
        "Teamwork",
        "Problem Solving",
        "Critical Thinking",
        "Time Management",
        "Leadership",
        "Adaptability",
        "Creativity",
        "Presentation Skills",
    }
    assert expected_soft_skills <= skill_names
    assert sum(skill.category == "soft" for skill in skills) >= 8

    with (PROJECT_ROOT / "data" / "careers.json").open("r", encoding="utf-8") as handle:
        career_data = json.load(handle)
    assert career_data["data_label"].lower().startswith("sample data")

    paths = db.session.execute(db.select(CareerPath)).scalars().all()
    assert len(paths) == len(career_data["careers"])
    assert all(path.is_sample_data for path in paths)
    assert all(path.description.startswith("Sample data:") for path in paths)
    assert len(skills) == len(career_data["skills"])

    categories = db.session.execute(db.select(CareerCategory)).scalars().all()
    assert all(
        category.description.startswith("Sample data") for category in categories
    )
    users = db.session.execute(db.select(User)).scalars().all()
    assert all(user.name.startswith("Sample ") for user in users)
    employers = db.session.execute(db.select(EmployerProfile)).scalars().all()
    assert all(profile.company_name.startswith("Sample ") for profile in employers)
    courses = db.session.execute(db.select(Course)).scalars().all()
    assert all(course.description.startswith("Sample data.") for course in courses)
    jobs = db.session.execute(db.select(Job)).scalars().all()
    internships = db.session.execute(db.select(Internship)).scalars().all()
    assert all(job.description.startswith("Sample ") for job in jobs)
    assert all(
        internship.description.startswith("Sample ") for internship in internships
    )

    links = db.session.execute(db.select(CareerPathSkill)).scalars().all()
    links_by_path = {}
    for link in links:
        links_by_path.setdefault(link.career_path_id, []).append(link)
        assert link.weight > 0

    assert len(links) == sum(
        len(career["required_skills"]) for career in career_data["careers"]
    )
    for path in paths:
        requirements = links_by_path[path.id]
        soft_skill_count = sum(
            skill_by_id[link.skill_id].category == "soft" for link in requirements
        )
        assert len(requirements) >= 6
        assert soft_skill_count in {1, 2}
