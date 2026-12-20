from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user

from app.constants import (
    APPLICATION_STATUSES,
    PROFICIENCY_LEVELS,
    ROLE_EMPLOYER,
    STATUS_ACTION_LABELS,
)
from app.extensions import db
from app.forms.listings import InternshipForm, JobForm
from app.models import CareerCategory, EmployerProfile, Internship, Job
from app.services import listings as listing_service
from app.services import review as review_service
from app.utils.decorators import role_required, verified_employer_required
from app.utils.uploads import delete_cv, profile_photo_folder
from wtforms.fields.choices import SelectChoice

employer_bp = Blueprint("employer", __name__, url_prefix="/employer")
KINDS = "<any(jobs, internships):kind>"
SINGULAR = {"jobs": "job", "internships": "internship"}


def _profile() -> EmployerProfile:
    profile = EmployerProfile.query.filter_by(user_id=current_user.id).first()
    if profile is None:
        abort(404)
    return profile


def _form_for(kind, **kwargs):
    form = (JobForm if kind == "jobs" else InternshipForm)(**kwargs)
    names = [
        c.name
        for c in CareerCategory.query.filter_by(is_active=True).order_by(
            CareerCategory.name
        )
    ]
    form.category.choices = [SelectChoice("", "Select a category")] + [
        SelectChoice(n, n) for n in names
    ]
    return form


def _fill(listing, form, kind):
    listing.title = form.title.data.strip()
    listing.category = form.category.data
    listing.location = form.location.data.strip()
    listing.description = form.description.data.strip()
    listing.requirements = (form.requirements.data or "").strip() or None
    if kind == "jobs":
        listing.job_type = form.job_type.data
        listing.experience_level = form.experience_level.data
        listing.salary_min = form.salary_min.data
        listing.salary_max = form.salary_max.data
    else:
        listing.duration_months = form.duration_months.data
        listing.stipend = form.stipend.data


def _own_listing_or_404(kind, listing_id):
    listing = listing_service.own_listing_or_none(_profile(), kind, listing_id)
    if listing is None:
        abort(404)  # also what other employers' ids get: no hint that the record exists
    return listing


@employer_bp.get("/dashboard")
@role_required(ROLE_EMPLOYER)
def dashboard():
    profile = _profile()
    jobs = listing_service.own_listings(profile, "jobs")
    internships = listing_service.own_listings(profile, "internships")
    counts = review_service.status_counts(profile)
    return render_template(
        "employer/dashboard.html",
        open_jobs=sum(1 for j in jobs if j.is_active),
        open_internships=sum(1 for i in internships if i.is_active),
        applicants=sum(counts.values()),
        status_counts=counts,
        recent=review_service.recent_applications(profile),
    )


@employer_bp.get(f"/{KINDS}")
@role_required(ROLE_EMPLOYER)
def listings(kind):
    items = listing_service.own_listings(_profile(), kind)
    counts = listing_service.applicant_counts(kind, [item.id for item in items])
    return render_template(
        "employer/listings.html", kind=kind, items=items, counts=counts
    )


@employer_bp.route(f"/{KINDS}/new", methods=["GET", "POST"])
@verified_employer_required
def listing_new(kind):
    form = _form_for(kind)
    if form.validate_on_submit():
        listing = Job(source="employer") if kind == "jobs" else Internship()
        listing.employer_profile_id = _profile().id
        _fill(listing, form, kind)
        db.session.add(listing)
        db.session.commit()
        flash(f"Your {SINGULAR[kind]} was posted.", "success")
        return redirect(url_for("employer.listings", kind=kind))
    return render_template(
        "employer/listing_form.html", kind=kind, form=form, listing=None
    )


@employer_bp.route(f"/{KINDS}/<int:listing_id>/edit", methods=["GET", "POST"])
@verified_employer_required
def listing_edit(kind, listing_id):
    listing = _own_listing_or_404(kind, listing_id)
    form = _form_for(kind, obj=listing)
    if form.validate_on_submit():
        _fill(listing, form, kind)
        db.session.commit()
        flash("Changes saved.", "success")
        return redirect(url_for("employer.listings", kind=kind))
    return render_template(
        "employer/listing_form.html", kind=kind, form=form, listing=listing
    )


@employer_bp.post(f"/{KINDS}/<int:listing_id>/toggle")
@verified_employer_required
def listing_toggle(kind, listing_id):
    listing = _own_listing_or_404(kind, listing_id)
    listing.is_active = not listing.is_active
    db.session.commit()
    flash(
        (
            "Listing reopened."
            if listing.is_active
            else "Listing closed. Students can no longer see or apply to it."
        ),
        "info",
    )
    return redirect(url_for("employer.listings", kind=kind))


@employer_bp.post(f"/{KINDS}/<int:listing_id>/delete")
@verified_employer_required
def listing_delete(kind, listing_id):
    listing = _own_listing_or_404(kind, listing_id)
    cv_files = [application.cv_filename for application in listing.applications]
    db.session.delete(listing)  # its applications are removed with it
    db.session.commit()
    for (
        filename
    ) in cv_files:  # applicants' CV files are personal data: do not leave them behind
        delete_cv(filename, current_app.config["UPLOAD_FOLDER"])
    flash("Listing deleted.", "info")
    return redirect(url_for("employer.listings", kind=kind))


# ---------------------------------------------------------------------------------------
# Applicant review
# ---------------------------------------------------------------------------------------
def _application_or_404(application_id):
    application = review_service.get_owned_application(_profile(), application_id)
    if application is None:
        abort(404)  # also what other employers' ids get: no hint that the record exists
    return application


@employer_bp.get("/applications")
@role_required(ROLE_EMPLOYER)
def applications():
    profile = _profile()
    args = request.args
    status = args.get("status", "")
    kind = args.get("kind", "")
    listing_id = args.get("listing", type=int)
    q = args.get("q", "").strip()[:100]
    results = review_service.search_applications(
        profile,
        status=status,
        kind=kind,
        listing_id=listing_id,
        q=q,
        page=args.get("page", 1, type=int) or 1,
    )
    focus = None
    if kind in ("jobs", "internships") and listing_id:
        focus = listing_service.own_listing_or_none(profile, kind, listing_id)
    query_args = {
        k: v
        for k, v in {
            "status": status if status in APPLICATION_STATUSES else "",
            "kind": kind if focus else "",
            "listing": listing_id if focus else "",
            "q": q,
        }.items()
        if v
    }
    return render_template(
        "employer/applications.html",
        results=results,
        statuses=APPLICATION_STATUSES,
        status=status,
        q=q,
        focus=focus,
        focus_kind=kind,
        query_args=query_args,
        counts=review_service.status_counts(profile),
    )


@employer_bp.get("/applications/<int:application_id>")
@role_required(ROLE_EMPLOYER)
def application_detail(application_id):
    application = _application_or_404(application_id)
    return render_template(
        "employer/application_detail.html",
        application=application,
        summary=review_service.applicant_summary(application),
        next_statuses=review_service.next_statuses(application),
        action_labels=STATUS_ACTION_LABELS,
        levels=PROFICIENCY_LEVELS,
    )


@employer_bp.post("/applications/<int:application_id>/status")
@verified_employer_required
def application_status(application_id):
    application = _application_or_404(application_id)
    try:
        review_service.change_status(application, request.form.get("status", ""))
    except review_service.StatusError as error:
        flash(str(error), "danger")
    else:
        flash(
            f"Application marked as {application.status}. The student has been notified.",
            "success",
        )
    return redirect(
        url_for("employer.application_detail", application_id=application.id)
    )


@employer_bp.get("/applications/<int:application_id>/photo")
@role_required(ROLE_EMPLOYER)
def applicant_photo(application_id):
    """Serve an applicant's photo, but only to the employer they applied to."""
    application = _application_or_404(application_id)
    photo = application.student_profile.photo_path
    if not photo:
        abort(404)
    response = send_from_directory(
        profile_photo_folder(current_app.config["UPLOAD_FOLDER"]),
        photo.split("/")[-1],
        mimetype="image/jpeg",
    )
    response.headers["Cache-Control"] = "private, max-age=300"
    return response
