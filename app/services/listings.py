"""Searching and managing jobs and internships (no Flask request objects, so it is easy to test)."""

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.constants import KIND_INTERNSHIPS, KIND_JOBS
from app.extensions import db
from app.models import Application, EmployerProfile, Internship, Job, User

PAGE_SIZE = 9
MODELS = {KIND_JOBS: Job, KIND_INTERNSHIPS: Internship}


def model_for(kind: str):
    return MODELS[kind]


def escape_like(text: str) -> str:
    """Make '%', '_' and backslashes in a search term literal instead of wildcards."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def public_query(kind: str):
    """Listings a student may see: open, from an active AND verified employer."""
    model = model_for(kind)
    return (
        model.query.join(
            EmployerProfile, model.employer_profile_id == EmployerProfile.id
        )
        .join(User, User.id == EmployerProfile.user_id)
        .options(joinedload(model.employer_profile))
        .filter(
            model.is_active.is_(True),
            EmployerProfile.is_active.is_(True),
            User.is_active.is_(True),
            User.is_verified.is_(True),
        )
    )


def search(
    kind: str,
    *,
    q="",
    category="",
    location="",
    experience="",
    job_type="",
    page=1,
    per_page=PAGE_SIZE,
):
    """Filter the public listings and return a pagination object (newest first)."""
    model = model_for(kind)
    query = public_query(kind)
    q = (q or "").strip()[:100]
    if q:
        pattern = f"%{escape_like(q)}%"
        query = query.filter(
            db.or_(
                model.title.ilike(pattern, escape="\\"),
                EmployerProfile.company_name.ilike(pattern, escape="\\"),
            )
        )
    if category:
        query = query.filter(model.category == category)
    if location:
        query = query.filter(model.location == location)
    if kind == KIND_JOBS:
        if experience:
            query = query.filter(Job.experience_level == experience)
        if job_type:
            query = query.filter(Job.job_type == job_type)
    query = query.order_by(model.created_at.desc(), model.id.desc())
    return query.paginate(page=max(page, 1), per_page=per_page, error_out=False)


def filter_options(kind: str) -> dict:
    """Values offered in the filter drop-downs (taken from the listings that are actually open)."""
    model = model_for(kind)
    base = (
        public_query(kind)
        .with_entities(model.category, model.location)
        .distinct()
        .all()
    )
    return {
        "categories": sorted({c for c, _ in base if c}),
        "locations": sorted({loc for _, loc in base if loc}),
    }


def get_public_listing(kind: str, listing_id: int):
    return public_query(kind).filter(model_for(kind).id == listing_id).first()


def own_listings(profile: EmployerProfile, kind: str):
    model = model_for(kind)
    return (
        model.query.filter_by(employer_profile_id=profile.id)
        .order_by(model.created_at.desc(), model.id.desc())
        .all()
    )


def own_listing_or_none(profile: EmployerProfile, kind: str, listing_id: int):
    """Ownership check: another employer's id simply finds nothing."""
    return (
        model_for(kind)
        .query.filter_by(id=listing_id, employer_profile_id=profile.id)
        .first()
    )


def applicant_counts(kind: str, listing_ids: list[int]) -> dict[int, int]:
    if not listing_ids:
        return {}
    column = Application.job_id if kind == KIND_JOBS else Application.internship_id
    rows = (
        db.session.query(column, func.count(Application.id))
        .filter(column.in_(listing_ids))
        .group_by(column)
        .all()
    )
    return {listing_id: count for listing_id, count in rows}
