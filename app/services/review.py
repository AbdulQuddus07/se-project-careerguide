"""Employers reviewing applicants (no Flask request objects, so it is easy to test)."""

from sqlalchemy import func

from app.constants import (
    APPLICATION_STATUSES,
    KIND_INTERNSHIPS,
    KIND_JOBS,
    STATUS_TRANSITIONS,
)
from app.extensions import db
from app.models import (
    Application,
    EmployerProfile,
    Internship,
    Job,
    StudentProfile,
    User,
)
from app.models import Education
from app.services import profile as profile_service
from app.services.notifications import notify

PAGE_SIZE = 10
_STATUS_TEXT = {
    "shortlisted": "has been shortlisted",
    "interview": "has moved to the interview stage",
    "accepted": "has been accepted",
    "rejected": "was not successful this time",
}


class StatusError(ValueError):
    """A status change that is not allowed (safe to show to the employer)."""


def own_applications_query(profile: EmployerProfile):
    """Every application to one of THIS employer's jobs or internships, and nothing else."""
    return (
        Application.query.outerjoin(Job, Application.job_id == Job.id)
        .outerjoin(Internship, Application.internship_id == Internship.id)
        .filter(
            db.or_(
                Job.employer_profile_id == profile.id,
                Internship.employer_profile_id == profile.id,
            )
        )
    )


def search_applications(
    profile: EmployerProfile, *, status="", kind="", listing_id=None, q="", page=1
):
    query = own_applications_query(profile)
    if status in APPLICATION_STATUSES:
        query = query.filter(Application.status == status)
    if kind == KIND_JOBS and listing_id:
        query = query.filter(Application.job_id == listing_id)
    elif kind == KIND_INTERNSHIPS and listing_id:
        query = query.filter(Application.internship_id == listing_id)
    q = (q or "").strip()[:100]
    if q:
        pattern = (
            "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
        query = (
            query.join(
                StudentProfile, Application.student_profile_id == StudentProfile.id
            )
            .join(User, User.id == StudentProfile.user_id)
            .filter(User.name.ilike(pattern, escape="\\"))
        )
    query = query.order_by(Application.created_at.desc(), Application.id.desc())
    return query.paginate(page=max(page, 1), per_page=PAGE_SIZE, error_out=False)


def get_owned_application(profile: EmployerProfile, application_id: int):
    """Ownership check: an application to someone else's listing is simply not found."""
    return (
        own_applications_query(profile).filter(Application.id == application_id).first()
    )


def status_counts(profile: EmployerProfile) -> dict[str, int]:
    rows = (
        own_applications_query(profile)
        .with_entities(Application.status, func.count(Application.id))
        .group_by(Application.status)
        .all()
    )
    counts = dict.fromkeys(APPLICATION_STATUSES, 0)
    counts.update({status: count for status, count in rows})
    return counts


def recent_applications(profile: EmployerProfile, limit: int = 5):
    return (
        own_applications_query(profile)
        .order_by(Application.created_at.desc(), Application.id.desc())
        .limit(limit)
        .all()
    )


def next_statuses(application: Application) -> tuple[str, ...]:
    return STATUS_TRANSITIONS.get(application.status, ())


def change_status(application: Application, new_status: str) -> Application:
    """Move an application to its next status and tell the student."""
    if new_status not in next_statuses(application):
        raise StatusError(
            f"An application that is {application.status} cannot be changed to {new_status or 'that'}."
        )
    application.status = new_status
    listing = application.listing
    notify(
        application.student_profile.user_id,
        "Application update",
        f"Your application for {listing.title} at {listing.employer_profile.company_name} {_STATUS_TEXT[new_status]}.",
        link="/student/applications",
    )
    db.session.commit()
    return application


def applicant_summary(application: Application) -> dict:
    profile = application.student_profile
    return {
        "profile": profile,
        "user": profile.user,
        "education": Education.query.filter_by(student_profile_id=profile.id)
        .order_by(Education.end_year.desc())
        .all(),
        "skills": profile_service.skills_by_category(profile),
        "interests": profile_service.interest_list(profile),
    }
