"""Applying for jobs and internships."""

from sqlalchemy.exc import IntegrityError

from app.constants import KIND_JOBS
from app.extensions import db
from app.models import Application, StudentProfile
from app.services.notifications import notify
from app.services import cv as cv_service
from app.services.cv_pdf import render_cv_pdf
from app.utils.uploads import delete_cv, save_cv, save_generated_pdf


class ApplicationError(ValueError):
    """A problem that is safe to show to the student."""


def existing_application(profile: StudentProfile, kind: str, listing_id: int):
    column = Application.job_id if kind == KIND_JOBS else Application.internship_id
    return Application.query.filter(
        Application.student_profile_id == profile.id, column == listing_id
    ).first()


def apply(
    profile: StudentProfile,
    kind: str,
    listing,
    cover_note: str | None,
    cv_storage,
    upload_root,
    use_built_cv: bool = False,
) -> Application:
    """Create an application with an uploaded CV and notify the employer.

    `listing` must come from `listings.get_public_listing`, so it is open and its employer is verified.
    """
    if existing_application(profile, kind, listing.id):
        raise ApplicationError("You have already applied to this listing.")
    resume_id = None
    if use_built_cv:
        resume = cv_service.get_resume(profile)
        data = cv_service.build_cv_data(profile.user, profile, resume)
        if resume is None or not data.has_content:
            raise ApplicationError(
                "Your CV is empty. Add your details in the CV builder first."
            )
        # A snapshot: later edits to the CV do not change what this employer received.
        stored_name, display_name = save_generated_pdf(
            render_cv_pdf(data), profile.user.name, upload_root
        )
        resume_id = resume.id
    else:
        stored_name, display_name = save_cv(
            cv_storage, upload_root
        )  # raises UploadError for bad files
    application = Application(
        resume_id=resume_id,
        student_profile_id=profile.id,
        cv_filename=stored_name,
        cv_original_name=display_name,
        cover_note=(cover_note or "").strip() or None,
        status="pending",
    )
    if kind == KIND_JOBS:
        application.job_id = listing.id
    else:
        application.internship_id = listing.id
    db.session.add(application)
    try:
        db.session.flush()
    except (
        IntegrityError
    ):  # two quick clicks: the unique constraint is the final safety net
        db.session.rollback()
        delete_cv(stored_name, upload_root)
        raise ApplicationError("You have already applied to this listing.") from None

    employer_user_id = listing.employer_profile.user_id
    notify(
        employer_user_id,
        "New application",
        f"{profile.user.name} applied for {listing.title}.",
        link=f"/employer/{kind}",
    )
    db.session.commit()
    return application


def student_applications(profile: StudentProfile) -> list[Application]:
    return (
        Application.query.filter_by(student_profile_id=profile.id)
        .order_by(Application.created_at.desc(), Application.id.desc())
        .all()
    )


def can_view_application(user, application: Application) -> bool:
    """Who may download an application's CV: the applicant, the listing's employer, or an admin."""
    if user.role == "admin":
        return True
    if user.role == "student":
        return application.student_profile.user_id == user.id
    if user.role == "employer":
        listing = application.listing
        return listing is not None and listing.employer_profile.user_id == user.id
    return False
