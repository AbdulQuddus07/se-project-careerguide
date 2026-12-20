"""CV builder business logic (no Flask request objects, so it is easy to test).

The student's name, email, phone and skills come from their account and profile; the objective,
education, experience, projects and certifications are entered in the CV builder. The same
`CvData` feeds both the on-screen preview and the PDF, so they can never disagree.
"""

from dataclasses import dataclass, field

from app.constants import PROFICIENCY_LEVELS, SKILL_SOFT, SKILL_TECHNICAL
from app.extensions import db
from app.models import (
    Education,
    Resume,
    ResumeCertification,
    ResumeEducation,
    ResumeExperience,
    ResumeProject,
)
from app.services import profile as profile_service

SECTION_MODELS = {
    "education": ResumeEducation,
    "experience": ResumeExperience,
    "projects": ResumeProject,
    "certifications": ResumeCertification,
}
SECTION_LIMIT = 10  # entries per section, so a CV stays a sensible length


class CvError(ValueError):
    """A problem that is safe to show to the student."""


@dataclass
class CvData:
    name: str
    email: str
    phone: str
    summary: str
    education: list = field(default_factory=list)
    technical_skills: list = field(default_factory=list)
    soft_skills: list = field(default_factory=list)
    experience: list = field(default_factory=list)
    projects: list = field(default_factory=list)
    certifications: list = field(default_factory=list)

    @property
    def has_content(self) -> bool:
        return bool(
            self.summary
            or self.education
            or self.experience
            or self.projects
            or self.certifications
            or self.technical_skills
            or self.soft_skills
        )


def get_resume(profile) -> Resume | None:
    return (
        Resume.query.filter_by(student_profile_id=profile.id, is_active=True)
        .order_by(Resume.id)
        .first()
    )


def get_or_create_resume(profile) -> Resume:
    resume = get_resume(profile)
    if resume is None:
        resume = Resume(student_profile_id=profile.id, title="My CV")
        db.session.add(resume)
        db.session.commit()
    return resume


def _years(start, end) -> str:
    if start and end:
        return f"{start} - {end}"
    if start:
        return f"{start} - present"
    return str(end) if end else ""


def build_cv_data(user, profile, resume: Resume | None) -> CvData:
    skills = profile_service.skills_by_category(profile)

    def label(row):
        student_skill, skill = row
        return f"{skill.name} ({PROFICIENCY_LEVELS.get(student_skill.proficiency, '')})".replace(
            " ()", ""
        )

    data = CvData(
        name=user.name,
        email=user.email,
        phone=profile.phone or "",
        summary=(resume.summary or "") if resume else "",
        technical_skills=[label(r) for r in skills[SKILL_TECHNICAL]],
        soft_skills=[label(r) for r in skills[SKILL_SOFT]],
    )
    if resume is None:
        return data
    data.education = [
        {
            "id": e.id,
            "title": e.degree,
            "place": e.institution,
            "years": _years(e.start_year, e.end_year),
        }
        for e in resume.education
    ]
    data.experience = [
        {
            "id": x.id,
            "title": x.position,
            "place": x.organization,
            "years": " - ".join(part for part in (x.start_date, x.end_date) if part),
            "description": x.description or "",
        }
        for x in resume.experience
    ]
    data.projects = [
        {
            "id": x.id,
            "title": x.name,
            "description": x.description or "",
            "link": x.link or "",
        }
        for x in resume.projects
    ]
    data.certifications = [
        {
            "id": x.id,
            "title": x.name,
            "place": x.issuer or "",
            "years": str(x.year) if x.year else "",
        }
        for x in resume.certifications
    ]
    return data


def add_item(resume: Resume, section: str, values: dict):
    model = SECTION_MODELS[section]
    if model.query.filter_by(resume_id=resume.id).count() >= SECTION_LIMIT:
        raise CvError(f"You can add up to {SECTION_LIMIT} entries in this section.")
    item = model(resume_id=resume.id, **values)
    db.session.add(item)
    db.session.commit()
    return item


def get_item(resume: Resume, section: str, item_id: int):
    """Ownership check: an item of someone else's CV is simply not found."""
    return (
        SECTION_MODELS[section].query.filter_by(id=item_id, resume_id=resume.id).first()
    )


def has_profile_education(profile) -> bool:
    return Education.query.filter_by(student_profile_id=profile.id).first() is not None


def _composed_degree(entry) -> str:
    """How a profile education entry's degree is written on the CV."""
    degree = (
        f"{entry.degree}, {entry.field_of_study}"
        if entry.field_of_study
        else entry.degree
    )
    return degree[:150]


def import_profile_education(resume: Resume, profile) -> int:
    """Copy the student's profile education into the CV (skipping entries already there). Returns how many were added."""
    existing = {
        (e.institution.lower(), e.degree.lower(), e.start_year, e.end_year)
        for e in resume.education
    }
    added = 0
    for entry in Education.query.filter_by(student_profile_id=profile.id).all():
        degree = _composed_degree(entry)
        key = (
            entry.institution.lower(),
            degree.lower(),
            entry.start_year,
            entry.end_year,
        )
        if key in existing or len(resume.education) + added >= SECTION_LIMIT:
            continue
        db.session.add(
            ResumeEducation(
                resume_id=resume.id,
                institution=entry.institution,
                degree=degree,
                start_year=entry.start_year,
                end_year=entry.end_year,
            )
        )
        existing.add(key)
        added += 1
    db.session.commit()
    return added


def checklist(data: CvData) -> list[tuple[str, bool]]:
    """What a good CV usually contains, and whether this one has it yet."""
    return [
        ("Phone number (add it on your profile)", bool(data.phone)),
        ("Career objective", bool(data.summary)),
        ("At least one education entry", bool(data.education)),
        (
            "At least three technical skills (add them under Skills)",
            len(data.technical_skills) >= 3,
        ),
        ("At least one soft skill", bool(data.soft_skills)),
        ("Experience or a project", bool(data.experience or data.projects)),
    ]
