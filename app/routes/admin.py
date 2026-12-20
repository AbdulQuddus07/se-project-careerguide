import csv
import io
import json

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.constants import ROLE_ADMIN, ROLE_EMPLOYER, ROLE_STUDENT
from app.extensions import db
from app.forms.admin import EngineWeightsForm
from app.models import (
    Application,
    AuditLog,
    Course,
    EmployerProfile,
    EngineWeight,
    Internship,
    Job,
    QuizResult,
    User,
)
from app.services.recommendation import COMPONENT_LABELS, DEFAULT_WEIGHTS
from app.utils.decorators import role_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.get("/dashboard")
@role_required(ROLE_ADMIN)
def dashboard():
    counts = {
        "students": User.query.filter_by(role=ROLE_STUDENT).count(),
        "employers": User.query.filter_by(role=ROLE_EMPLOYER).count(),
        "unverified": User.query.filter_by(
            role=ROLE_EMPLOYER, is_verified=False
        ).count(),
        "jobs": Job.query.count(),
        "internships": Internship.query.count(),
        "applications": Application.query.count(),
        "courses": Course.query.count(),
        "quizzes": QuizResult.query.count(),
    }
    status_rows = db.session.execute(
        db.select(Application.status, db.func.count(Application.id)).group_by(
            Application.status
        )
    ).all()
    app_status_counts = {row[0]: row[1] for row in status_rows}
    return render_template(
        "admin/dashboard.html",
        counts=counts,
        app_status_counts=app_status_counts,
    )


@admin_bp.route("/engine-weights", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def engine_weights():
    """Tune how much each factor counts in the recommendation score (must add up to 1.00)."""
    stored = {w.name: w for w in EngineWeight.query.all()}
    form = EngineWeightsForm(
        data={
            name: stored[name].weight if name in stored else default
            for name, default in DEFAULT_WEIGHTS.items()
        }
    )
    if form.validate_on_submit():
        before = {name: stored[name].weight for name in stored}
        after = {}
        for name in DEFAULT_WEIGHTS:
            value = round(float(form[name].data), 4)
            after[name] = value
            if name in stored:
                stored[name].weight = value
            else:
                db.session.add(EngineWeight(name=name, weight=value))
        db.session.add(
            AuditLog(
                user_id=current_user.id,
                action="engine_weights_updated",
                details=json.dumps({"before": before, "after": after}),
            )
        )
        db.session.commit()
        flash(
            "Engine weights saved. New recommendations use them immediately.", "success"
        )
        return redirect(url_for("admin.engine_weights"))
    return render_template(
        "admin/engine_weights.html",
        form=form,
        labels=COMPONENT_LABELS,
        defaults=DEFAULT_WEIGHTS,
        names=list(DEFAULT_WEIGHTS),
    )


@admin_bp.get("/employers")
@role_required(ROLE_ADMIN)
def employers():
    rows = db.session.execute(
        db.select(User, EmployerProfile)
        .outerjoin(EmployerProfile, EmployerProfile.user_id == User.id)
        .where(User.role == ROLE_EMPLOYER)
        .order_by(User.is_verified.asc(), User.created_at.desc())
    ).all()
    return render_template("admin/employers.html", employers=rows)


@admin_bp.post("/employers/<int:user_id>/verify")
@role_required(ROLE_ADMIN)
def verify_employer(user_id):
    user = db.session.execute(
        db.select(User).where(User.id == user_id, User.role == ROLE_EMPLOYER)
    ).scalar_one_or_none()
    if user is None:
        flash("Employer not found.", "danger")
        return redirect(url_for("admin.employers"))
    user.is_verified = True
    db.session.add(
        AuditLog(
            user_id=current_user.id,
            action="employer_verified",
            details=json.dumps({"employer_user_id": user.id, "email": user.email}),
        )
    )
    db.session.commit()
    flash(f"Verified employer {user.email}.", "success")
    return redirect(url_for("admin.employers"))


@admin_bp.post("/employers/<int:user_id>/toggle")
@role_required(ROLE_ADMIN)
def toggle_employer(user_id):
    user = db.session.execute(
        db.select(User).where(User.id == user_id, User.role == ROLE_EMPLOYER)
    ).scalar_one_or_none()
    if user is None:
        flash("Employer not found.", "danger")
        return redirect(url_for("admin.employers"))
    user.is_active = not user.is_active
    db.session.commit()
    state = "activated" if user.is_active else "deactivated"
    flash(f"Employer {user.email} {state}.", "info")
    return redirect(url_for("admin.employers"))


@admin_bp.route("/courses", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def courses():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        provider = request.form.get("provider", "").strip()
        url_val = request.form.get("url", "").strip()
        category = request.form.get("category", "").strip() or "General"
        description = request.form.get("description", "").strip()
        if not title or not provider or not url_val:
            flash("Title, provider, and URL are required.", "danger")
        else:
            db.session.add(
                Course(
                    title=title,
                    provider=provider,
                    url=url_val,
                    category=category,
                    description=description,
                    is_active=True,
                )
            )
            db.session.commit()
            flash(f"Course '{title}' added.", "success")
        return redirect(url_for("admin.courses"))

    items = list(db.session.execute(db.select(Course).order_by(Course.id.desc())).scalars())
    return render_template("admin/courses.html", courses=items)


@admin_bp.post("/courses/<int:course_id>/toggle")
@role_required(ROLE_ADMIN)
def toggle_course(course_id):
    course = db.session.get(Course, course_id)
    if course is None:
        flash("Course not found.", "danger")
        return redirect(url_for("admin.courses"))
    course.is_active = not course.is_active
    db.session.commit()
    flash(f"Course '{course.title}' {'enabled' if course.is_active else 'disabled'}.", "info")
    return redirect(url_for("admin.courses"))


@admin_bp.get("/reports")
@role_required(ROLE_ADMIN)
def reports():
    logs = list(
        db.session.execute(
            db.select(AuditLog).order_by(AuditLog.created_at.desc()).limit(25)
        ).scalars()
    )
    return render_template("admin/reports.html", logs=logs)


@admin_bp.get("/reports/export.csv")
@role_required(ROLE_ADMIN)
def export_csv():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Type", "ID", "Email/Title", "Status/Role", "Created"])
    for u in db.session.execute(db.select(User).order_by(User.id.asc())).scalars():
        writer.writerow(["User", u.id, u.email, f"{u.role} (verified={u.is_verified})", u.created_at])
    for a in db.session.execute(db.select(Application).order_by(Application.id.asc())).scalars():
        writer.writerow(["Application", a.id, f"student={a.student_profile_id}", a.status, a.created_at])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=careerguide_report.csv"},
    )
