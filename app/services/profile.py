"""Student profile business logic (kept free of Flask request objects so it is easy to test)."""

from app.constants import SKILL_SOFT, SKILL_TECHNICAL
from app.extensions import db
from app.models import Education, Skill, StudentProfile, StudentSkill

MAX_INTERESTS = 10
MAX_INTEREST_LENGTH = 40
MIN_TECHNICAL_SKILLS = 3


def get_or_create_profile(user) -> StudentProfile:
    profile = StudentProfile.query.filter_by(user_id=user.id).first()
    if profile is None:
        profile = StudentProfile(user_id=user.id)
        db.session.add(profile)
        db.session.commit()
    return profile


def normalize_interests(text: str | None) -> str:
    """'AI,  web ,AI' -> 'AI, web' (trimmed, de-duplicated, limited in number and length)."""
    seen, cleaned = set(), []
    for part in (text or "").replace(";", ",").split(","):
        item = " ".join(part.split())[:MAX_INTEREST_LENGTH]
        if item and item.lower() not in seen:
            seen.add(item.lower())
            cleaned.append(item)
    return ", ".join(cleaned[:MAX_INTERESTS])


def interest_list(profile: StudentProfile) -> list[str]:
    return [
        item.strip() for item in (profile.interests or "").split(",") if item.strip()
    ]


def skills_by_category(
    profile: StudentProfile,
) -> dict[str, list[tuple[StudentSkill, Skill]]]:
    rows = (
        db.session.query(StudentSkill, Skill)
        .join(Skill, Skill.id == StudentSkill.skill_id)
        .filter(StudentSkill.student_profile_id == profile.id)
        .order_by(Skill.name)
        .all()
    )
    grouped = {SKILL_TECHNICAL: [], SKILL_SOFT: []}
    for student_skill, skill in rows:
        grouped.setdefault(skill.category, []).append((student_skill, skill))
    return grouped


def upsert_skill(profile: StudentProfile, skill_id: int, proficiency: int) -> bool:
    """Add a skill or change its level. Returns True when a new skill was added."""
    existing = StudentSkill.query.filter_by(
        student_profile_id=profile.id, skill_id=skill_id
    ).first()
    if existing:
        existing.proficiency = proficiency
        created = False
    else:
        db.session.add(
            StudentSkill(
                student_profile_id=profile.id,
                skill_id=skill_id,
                proficiency=proficiency,
            )
        )
        created = True
    db.session.commit()
    return created


def profile_completion(profile: StudentProfile) -> dict:
    """Return the completion percentage plus which items are done and which are missing.

    Ten equally weighted checks, so each one is worth 10 percentage points.
    """
    skills = skills_by_category(profile)
    education_count = Education.query.filter_by(student_profile_id=profile.id).count()
    checks = [
        ("phone", "Phone number", bool(profile.phone)),
        ("university", "University", bool(profile.university)),
        ("degree", "Degree", bool(profile.degree)),
        ("interests", "Interests", bool(profile.interests)),
        ("preferred_field", "Preferred career field", bool(profile.preferred_field)),
        (
            "experience",
            "Experience (or a note that you are just starting)",
            bool(profile.experience),
        ),
        ("education", "At least one education entry", education_count >= 1),
        (
            "technical_skills",
            f"At least {MIN_TECHNICAL_SKILLS} technical skills",
            len(skills[SKILL_TECHNICAL]) >= MIN_TECHNICAL_SKILLS,
        ),
        ("soft_skills", "At least one soft skill", len(skills[SKILL_SOFT]) >= 1),
        ("photo", "Profile photo", bool(profile.photo_path)),
    ]
    done = [label for _, label, ok in checks if ok]
    missing = [label for _, label, ok in checks if not ok]
    return {
        "percent": round(100 * len(done) / len(checks)),
        "done": done,
        "missing": missing,
    }
