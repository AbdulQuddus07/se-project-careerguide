import re

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask import make_response
from flask_login import current_user

from app.constants import ROLE_STUDENT
from app.extensions import db
from app.forms.cv import SECTION_FORMS, SummaryForm
from app.services import ai_chat
from app.services import cv as cv_service
from app.services import profile as profile_service
from app.services.cv_pdf import render_cv_pdf
from app.utils.decorators import role_required

cv_bp = Blueprint("cv", __name__, url_prefix="/student/cv")
SECTIONS = "<any(education, experience, projects, certifications):section>"
SECTION_TITLES = {
    "education": "Education",
    "experience": "Work experience",
    "projects": "Projects",
    "certifications": "Certifications",
}


def _context():
    profile = profile_service.get_or_create_profile(current_user)
    resume = cv_service.get_or_create_resume(profile)
    return profile, resume


def _render_builder(profile, resume, forms=None, summary_form=None):
    data = cv_service.build_cv_data(current_user, profile, resume)
    forms = forms or {}
    return render_template(
        "student/cv_builder.html",
        data=data,
        checklist=cv_service.checklist(data),
        summary_form=summary_form or SummaryForm(data={"summary": resume.summary}),
        forms={
            name: forms.get(name) or form_class()
            for name, form_class in SECTION_FORMS.items()
        },
        titles=SECTION_TITLES,
        has_profile_education=cv_service.has_profile_education(profile),
        limit=cv_service.SECTION_LIMIT,
    )


@cv_bp.get("/")
@role_required(ROLE_STUDENT)
def builder():
    profile, resume = _context()
    return _render_builder(profile, resume)


@cv_bp.post("/summary")
@role_required(ROLE_STUDENT)
def save_summary():
    profile, resume = _context()
    form = SummaryForm()
    if form.validate_on_submit():
        resume.summary = (form.summary.data or "").strip() or None
        db.session.commit()
        flash("Career objective saved.", "success")
        return redirect(url_for("cv.builder"))
    return _render_builder(profile, resume, summary_form=form)


@cv_bp.post("/ai-summary")
@role_required(ROLE_STUDENT)
def ai_summary():
    profile, resume = _context()
    resume.summary = ai_chat.generate_cv_summary(profile, current_user.name)
    db.session.commit()
    flash("AI generated a tailored summary from your profile.", "success")
    return redirect(url_for("cv.builder") + "#summary")


@cv_bp.post(f"/{SECTIONS}/add")
@role_required(ROLE_STUDENT)
def add_item(section):
    profile, resume = _context()
    form = SECTION_FORMS[section]()
    if form.validate_on_submit():
        values = {
            name: (
                field.data.strip() or None
                if isinstance(field.data, str)
                else field.data
            )
            for name, field in form._fields.items()
            if name != "csrf_token"
        }
        try:
            cv_service.add_item(resume, section, values)
        except cv_service.CvError as error:
            flash(str(error), "danger")
        else:
            flash(f"{SECTION_TITLES[section]} entry added.", "success")
        return redirect(url_for("cv.builder") + f"#{section}")
    return _render_builder(profile, resume, forms={section: form})


@cv_bp.post(f"/{SECTIONS}/<int:item_id>/delete")
@role_required(ROLE_STUDENT)
def delete_item(section, item_id):
    _, resume = _context()
    item = cv_service.get_item(resume, section, item_id)
    if item is None:
        abort(404)
    db.session.delete(item)
    db.session.commit()
    flash("Entry removed.", "info")
    return redirect(url_for("cv.builder") + f"#{section}")


@cv_bp.post("/education/import")
@role_required(ROLE_STUDENT)
def import_education():
    profile, resume = _context()
    added = cv_service.import_profile_education(resume, profile)
    flash(
        (
            f"Added {added} education entr{'y' if added == 1 else 'ies'} from your profile."
            if added
            else "Nothing new to import from your profile."
        ),
        "success" if added else "info",
    )
    return redirect(url_for("cv.builder") + "#education")


@cv_bp.get("/preview")
@role_required(ROLE_STUDENT)
def preview():
    profile, resume = _context()
    return render_template(
        "student/cv_preview.html",
        data=cv_service.build_cv_data(current_user, profile, resume),
    )


@cv_bp.get("/download")
@role_required(ROLE_STUDENT)
def download():
    profile, resume = _context()
    pdf = render_cv_pdf(cv_service.build_cv_data(current_user, profile, resume))
    stem = re.sub(r"[^A-Za-z0-9]+", "_", current_user.name).strip("_") or "CV"
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f'attachment; filename="{stem}_CV.pdf"'
    response.headers["Cache-Control"] = "private, no-store"
    return response
