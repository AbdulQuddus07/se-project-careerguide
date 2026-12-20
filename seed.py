import json
from pathlib import Path

from flask import Flask
from werkzeug.security import generate_password_hash

from app import create_app
from app.constants import ROLE_ADMIN, ROLE_EMPLOYER, ROLE_STUDENT
from app.extensions import db
from app.models import (
    User,
    StudentProfile,
    EmployerProfile,
    Skill,
    CareerCategory,
    CareerPath,
    CareerPathSkill,
    Job,
    Internship,
    Course,
    EngineWeight,
    InterviewQuestion,
)


BASE_DIR = Path(__file__).resolve().parent


def get_or_create(model, defaults=None, **filters):
    if model is User:
        identity = {"email": filters["email"]}
    elif model is EmployerProfile:
        identity = {"user_id": filters["user_id"]}
    elif model is StudentProfile:
        identity = {"user_id": filters["user_id"]}
    elif model in (Skill, CareerCategory):
        identity = {"name": filters["name"]}
    elif model is CareerPath:
        identity = {"title": filters["title"]}
    elif model is CareerPathSkill:
        identity = {
            "career_path_id": filters["career_path_id"],
            "skill_id": filters["skill_id"],
        }
    elif model is EngineWeight:
        identity = {"name": filters["name"]}
    elif model is Course:
        identity = {"title": filters["title"]}
    elif model is Job:
        identity = {"title": filters["title"]}
    elif model is Internship:
        identity = {"title": filters["title"]}
    else:
        identity = filters

    record = db.session.execute(
        db.select(model).filter_by(**identity)
    ).scalar_one_or_none()
    if record:
        return record
    record = model(**filters, **(defaults or {}))
    db.session.add(record)
    db.session.flush()
    return record


def _seed_listings(employer_profiles) -> None:
    """Load the sample jobs and internships (matched by employer + title, so re-running never duplicates)."""
    with (BASE_DIR / "data" / "listings.json").open("r", encoding="utf-8") as handle:
        listings = json.load(handle)
    for kind, model in (("jobs", Job), ("internships", Internship)):
        for item in listings[kind]:
            employer = employer_profiles[item["employer"]]
            fields = {k: v for k, v in item.items() if k != "employer"}
            record = model.query.filter_by(employer_profile_id=employer.id, title=item["title"]).first()
            if record is None:
                record = model(employer_profile_id=employer.id, **fields)
                if kind == "jobs":
                    record.source = "seed"
                db.session.add(record)
            else:
                for key, value in fields.items():
                    setattr(record, key, value)


def seed(app: Flask | None = None) -> None:
    """Load labelled sample records; repeated runs update rather than duplicate data."""
    app = app or create_app()
    with app.app_context():
        db.create_all()

        weights = {
            "skill_match": 0.50,
            "interest_match": 0.20,
            "degree_relevance": 0.15,
            "soft_skill_match": 0.10,
            "preferred_field_match": 0.05,
        }
        for name, weight in weights.items():
            weight_record = get_or_create(EngineWeight, name=name, weight=weight)
            weight_record.weight = weight

        admin = get_or_create(
            User,
            name="Sample Admin",
            email="admin@careerguide.local",
            password_hash=generate_password_hash("Admin@123"),
            role=ROLE_ADMIN,
            is_verified=True,
        )
        admin.set_password("Admin@123")

        employers = [
            ("Sample Tech Employer", "tech@careerguide.local", "Sample Tech Pakistan"),
            (
                "Sample Business Employer",
                "business@careerguide.local",
                "Sample Business Pakistan",
            ),
        ]
        employer_profiles = []
        for name, email, company in employers:
            user = get_or_create(
                User,
                name=name,
                email=email,
                password_hash=generate_password_hash("Employer@123"),
                role=ROLE_EMPLOYER,
                is_verified=True,
            )
            user.set_password("Employer@123")
            profile = get_or_create(
                EmployerProfile, user_id=user.id, company_name=company
            )
            employer_profiles.append(profile)

        students = [
            (
                "Sample Student One",
                "student1@careerguide.local",
                "FAST University",
                "BS Computer Science",
            ),
            (
                "Sample Student Two",
                "student2@careerguide.local",
                "NED University",
                "BS Software Engineering",
            ),
            (
                "Sample Student Three",
                "student3@careerguide.local",
                "University of Karachi",
                "BS Business Analytics",
            ),
        ]
        for name, email, university, degree in students:
            user = get_or_create(
                User,
                name=name,
                email=email,
                password_hash=generate_password_hash("Student@123"),
                role=ROLE_STUDENT,
            )
            user.set_password("Student@123")
            get_or_create(
                StudentProfile, user_id=user.id, university=university, degree=degree
            )

        with (BASE_DIR / "data" / "careers.json").open("r", encoding="utf-8") as handle:
            career_data = json.load(handle)

        skill_records = {}
        for skill in career_data["skills"]:
            record = get_or_create(
                Skill,
                name=skill["name"],
                category=skill["category"],
                is_sample_data=True,
            )
            record.category = skill["category"]
            record.is_sample_data = True
            skill_records[skill["name"]] = record

        for career in career_data["careers"]:
            category = get_or_create(
                CareerCategory,
                name=career["category"],
                description=f"Sample data career category: {career['category']}.",
            )
            if not category.description:
                category.description = (
                    f"Sample data career category: {career['category']}."
                )
            path = get_or_create(
                CareerPath,
                title=career["title"],
                category_id=category.id,
                description=f"Sample data: {career['description']}",
                sample_salary_min=career["salary_min"],
                sample_salary_max=career["salary_max"],
                is_sample_data=True,
            )
            path.category_id = category.id
            path.description = f"Sample data: {career['description']}"
            path.sample_salary_min = career["salary_min"]
            path.sample_salary_max = career["salary_max"]
            path.is_sample_data = True

            expected_skill_ids = set()
            for requirement in career["required_skills"]:
                skill_id = skill_records[requirement["name"]].id
                expected_skill_ids.add(skill_id)
                link = get_or_create(
                    CareerPathSkill,
                    career_path_id=path.id,
                    skill_id=skill_id,
                    weight=requirement["weight"],
                    required_level=requirement.get("required_level", 3),
                )
                link.weight = requirement["weight"]
                link.required_level = requirement.get("required_level", 3)

            existing_links = db.session.execute(
                db.select(CareerPathSkill).where(
                    CareerPathSkill.career_path_id == path.id
                )
            ).scalars()
            for existing_link in existing_links:
                if existing_link.skill_id not in expected_skill_ids:
                    db.session.delete(existing_link)

        with (BASE_DIR / "data" / "courses.json").open("r", encoding="utf-8") as handle:
            courses = json.load(handle)
        course_titles = {course["title"] for course in courses}
        for course in courses:
            course_record = get_or_create(
                Course,
                title=course["title"],
                provider=course["provider"],
                url=course["url"],
                description=course["description"],
                category=course["category"],
            )
            course_record.provider = course["provider"]
            course_record.url = course["url"]
            course_record.description = course["description"]
            course_record.category = course["category"]

        existing_sample_courses = db.session.execute(
            db.select(Course).where(Course.description.like("Sample%"))
        ).scalars()
        for existing_course in existing_sample_courses:
            if existing_course.title not in course_titles:
                db.session.delete(existing_course)

        get_or_create(
            Job,
            employer_profile_id=employer_profiles[0].id,
            title="Sample Junior Python Developer",
            category="Technology",
            location="Karachi",
            description="Sample seeded Python developer role.",
            requirements="Python, Git",
            job_type="full-time",
            experience_level="entry",
            salary_min=80000,
            salary_max=120000,
            source="seed",
        )
        get_or_create(
            Internship,
            employer_profile_id=employer_profiles[1].id,
            title="Sample Data Analyst Intern",
            category="Data",
            location="Lahore",
            description="Sample seeded internship.",
            requirements="Excel, SQL",
            duration_months=3,
            stipend=30000,
        )

        _seed_listings(employer_profiles)

        questions_path = BASE_DIR / "data" / "interview_questions.json"
        if questions_path.exists():
            with questions_path.open("r", encoding="utf-8") as handle:
                questions_data = json.load(handle)
            for item in questions_data:
                cat_name = item.get("category")
                cat_obj = None
                if cat_name:
                    cat_obj = db.session.execute(
                        db.select(CareerCategory).where(CareerCategory.name == cat_name)
                    ).scalar_one_or_none()
                    if cat_obj is None:
                        cat_obj = CareerCategory(
                            name=cat_name,
                            description=f"Sample data: {cat_name}",
                        )
                        db.session.add(cat_obj)
                        db.session.flush()
                existing_q = db.session.execute(
                    db.select(InterviewQuestion).where(
                        InterviewQuestion.question == item["question"]
                    )
                ).scalar_one_or_none()
                payload = json.dumps(
                    {
                        "options": item.get("options", []),
                        "correct": item.get("correct", 0),
                        "explanation": item.get("explanation", ""),
                    }
                )
                if existing_q is None:
                    db.session.add(
                        InterviewQuestion(
                            career_category_id=cat_obj.id if cat_obj else None,
                            question=item["question"],
                            answer=payload,
                            difficulty=item.get("difficulty", "medium"),
                            is_active=True,
                        )
                    )
                else:
                    existing_q.career_category_id = cat_obj.id if cat_obj else None
                    existing_q.answer = payload
                    existing_q.difficulty = item.get("difficulty", "medium")
                    existing_q.is_active = True

        db.session.commit()
        print(f"{career_data['data_label']} Records loaded successfully.")


if __name__ == "__main__":
    seed()
