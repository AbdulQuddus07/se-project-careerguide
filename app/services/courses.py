"""Course catalog and student enrollment/progress services."""

from app.extensions import db
from app.models import Course, CourseEnrollment
from app.services.listings import escape_like
from app.utils.time import utc_now


def list_categories() -> list[str]:
    """Return sorted distinct categories for active courses."""
    rows = db.session.execute(
        db.select(Course.category)
        .where(Course.is_active.is_(True), Course.category.isnot(None))
        .distinct()
        .order_by(Course.category.asc())
    ).scalars()
    return [c for c in rows if c]


def list_courses(category: str | None = None, q: str | None = None) -> list[Course]:
    """Return active courses filtered by category and optional search query."""
    stmt = db.select(Course).where(Course.is_active.is_(True))
    if category:
        stmt = stmt.where(Course.category == category)
    if q:
        pattern = f"%{escape_like(q.strip())}%"
        stmt = stmt.where(
            db.or_(
                Course.title.ilike(pattern, escape="\\"),
                Course.provider.ilike(pattern, escape="\\"),
                Course.description.ilike(pattern, escape="\\"),
            )
        )
    return list(db.session.execute(stmt.order_by(Course.title.asc())).scalars())


def student_enrollments(profile_id: int) -> dict[int, CourseEnrollment]:
    """Return a mapping of course_id -> CourseEnrollment for a student."""
    rows = db.session.execute(
        db.select(CourseEnrollment).where(CourseEnrollment.student_profile_id == profile_id)
    ).scalars()
    return {row.course_id: row for row in rows}


def enroll(profile_id: int, course_id: int) -> CourseEnrollment:
    """Enroll a student in an active course (idempotent)."""
    course = db.session.execute(
        db.select(Course).where(Course.id == course_id, Course.is_active.is_(True))
    ).scalar_one_or_none()
    if course is None:
        raise ValueError("Course not found.")

    existing = db.session.execute(
        db.select(CourseEnrollment).where(
            CourseEnrollment.student_profile_id == profile_id,
            CourseEnrollment.course_id == course_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    enrollment = CourseEnrollment(
        student_profile_id=profile_id,
        course_id=course_id,
        progress=0,
        is_completed=False,
    )
    db.session.add(enrollment)
    db.session.commit()
    return enrollment


def update_progress(profile_id: int, course_id: int, progress: int) -> CourseEnrollment:
    """Update course progress (0-100) and mark completed at 100%."""
    enrollment = db.session.execute(
        db.select(CourseEnrollment).where(
            CourseEnrollment.student_profile_id == profile_id,
            CourseEnrollment.course_id == course_id,
        )
    ).scalar_one_or_none()
    if enrollment is None:
        enrollment = enroll(profile_id, course_id)

    clamped = max(0, min(100, int(progress)))
    enrollment.progress = clamped
    if clamped >= 100:
        enrollment.is_completed = True
        if enrollment.completed_at is None:
            enrollment.completed_at = utc_now()
    else:
        enrollment.is_completed = False
        enrollment.completed_at = None

    db.session.commit()
    return enrollment
