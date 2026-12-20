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
from wtforms.fields.choices import SelectChoice

from app.constants import PROFICIENCY_LEVELS, ROLE_STUDENT, SKILL_SOFT, SKILL_TECHNICAL
from app.extensions import db
from app.forms.listings import ApplyForm
from app.forms.student import EducationForm, PhotoForm, ProfileForm, SkillForm
from app.models import CareerCategory, Education, Skill, StudentSkill
from app.models import Application
from app.services import applications as application_service
from app.services import courses as course_service
from app.services import cv as cv_service
from app.services import interview as interview_service
from app.services import listings as listing_service
from app.services import profile as profile_service
from app.services import recommendation as engine
from app.utils.decorators import role_required
from app.utils.uploads import (
    UploadError,
    delete_profile_photo,
    profile_photo_folder,
    save_profile_photo,
)

student_bp = Blueprint("student", __name__, url_prefix="/student")


def _profile():
    return profile_service.get_or_create_profile(current_user)


def _field_choices():
    names = [
        c.name
        for c in CareerCategory.query.filter_by(is_active=True).order_by(
            CareerCategory.name
        )
    ]
    return [SelectChoice("", "Select a field")] + [
        SelectChoice(name, name) for name in names
    ]


def _render_profile(profile, profile_form=None, education_form=None, photo_form=None):
    if profile_form is None:
        profile_form = ProfileForm(
            data={
                "name": current_user.name,
                "phone": profile.phone,
                "university": profile.university,
                "degree": profile.degree,
                "preferred_field": profile.preferred_field or "",
                "interests": profile.interests,
                "experience": profile.experience,
            }
        )
    profile_form.preferred_field.choices = _field_choices()
    education = (
        Education.query.filter_by(student_profile_id=profile.id)
        .order_by(Education.end_year.desc())
        .all()
    )
    return render_template(
        "student/profile.html",
        profile=profile,
        profile_form=profile_form,
        education_form=education_form or EducationForm(),
        photo_form=photo_form or PhotoForm(),
        education=education,
        interests=profile_service.interest_list(profile),
        completion=profile_service.profile_completion(profile),
    )


@student_bp.get("/dashboard")
@role_required(ROLE_STUDENT)
def dashboard():
    profile = _profile()
    has_skills = bool(profile_service.skills_by_category(profile)[SKILL_TECHNICAL])
    top_matches = engine.recommend_for_profile(profile)[:3] if has_skills else []
    return render_template(
        "student/dashboard.html",
        profile=profile,
        completion=profile_service.profile_completion(profile),
        top_matches=top_matches,
    )


@student_bp.route("/profile", methods=["GET", "POST"])
@role_required(ROLE_STUDENT)
def profile():
    profile = _profile()
    form = ProfileForm()
    form.preferred_field.choices = _field_choices()
    if form.validate_on_submit():
        current_user.name = form.name.data.strip()
        profile.phone = (form.phone.data or "").strip() or None
        profile.university = (form.university.data or "").strip() or None
        profile.degree = (form.degree.data or "").strip() or None
        profile.preferred_field = form.preferred_field.data or None
        profile.interests = (
            profile_service.normalize_interests(form.interests.data) or None
        )
        profile.experience = (form.experience.data or "").strip() or None
        db.session.commit()
        flash("Profile saved.", "success")
        return redirect(url_for("student.profile"))
    if form.is_submitted():
        return _render_profile(profile, profile_form=form)
    return _render_profile(profile)


@student_bp.post("/profile/education")
@role_required(ROLE_STUDENT)
def add_education():
    profile = _profile()
    form = EducationForm()
    if form.validate_on_submit():
        db.session.add(
            Education(
                student_profile_id=profile.id,
                institution=form.institution.data.strip(),
                degree=form.degree.data.strip(),
                field_of_study=(form.field_of_study.data or "").strip() or None,
                start_year=form.start_year.data,
                end_year=form.end_year.data,
            )
        )
        db.session.commit()
        flash("Education added.", "success")
        return redirect(url_for("student.profile"))
    return _render_profile(profile, education_form=form)


@student_bp.post("/profile/education/<int:education_id>/delete")
@role_required(ROLE_STUDENT)
def delete_education(education_id):
    profile = _profile()
    # Looking the record up through the owner's profile means other students' ids give a 404.
    entry = Education.query.filter_by(
        id=education_id, student_profile_id=profile.id
    ).first_or_404()
    db.session.delete(entry)
    db.session.commit()
    flash("Education entry removed.", "info")
    return redirect(url_for("student.profile"))


@student_bp.post("/profile/photo")
@role_required(ROLE_STUDENT)
def upload_photo():
    profile = _profile()
    form = PhotoForm()
    if not form.validate_on_submit():
        for message in form.photo.errors:
            flash(message, "danger")
        return redirect(url_for("student.profile"))
    upload_root = current_app.config["UPLOAD_FOLDER"]
    try:
        new_name = save_profile_photo(form.photo.data, upload_root)
    except UploadError as error:
        flash(str(error), "danger")
        return redirect(url_for("student.profile"))
    delete_profile_photo(profile.photo_path, upload_root)
    profile.photo_path = new_name
    db.session.commit()
    flash("Profile photo updated.", "success")
    return redirect(url_for("student.profile"))


@student_bp.post("/profile/photo/delete")
@role_required(ROLE_STUDENT)
def remove_photo():
    profile = _profile()
    delete_profile_photo(profile.photo_path, current_app.config["UPLOAD_FOLDER"])
    profile.photo_path = None
    db.session.commit()
    flash("Profile photo removed.", "info")
    return redirect(url_for("student.profile"))


@student_bp.get("/profile/photo")
@role_required(ROLE_STUDENT)
def photo():
    """Serve the logged-in student's own photo (uploads are not in the public static folder)."""
    profile = _profile()
    if not profile.photo_path:
        abort(404)
    response = send_from_directory(
        profile_photo_folder(current_app.config["UPLOAD_FOLDER"]),
        profile.photo_path.split("/")[-1],
        mimetype="image/jpeg",
    )
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


def _skill_form():
    form = SkillForm()
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.name).all()
    form.skill_id.choices = [
        SelectChoice(s.id, s.name, optgroup="Technical skills")
        for s in skills
        if s.category == SKILL_TECHNICAL
    ] + [
        SelectChoice(s.id, s.name, optgroup="Soft skills")
        for s in skills
        if s.category == SKILL_SOFT
    ]
    return form


def _render_skills(profile, form):
    return render_template(
        "student/skills.html",
        form=form,
        grouped=profile_service.skills_by_category(profile),
        levels=PROFICIENCY_LEVELS,
        completion=profile_service.profile_completion(profile),
    )


@student_bp.get("/skills")
@role_required(ROLE_STUDENT)
def skills():
    return _render_skills(_profile(), _skill_form())


@student_bp.post("/skills")
@role_required(ROLE_STUDENT)
def save_skill():
    profile = _profile()
    form = _skill_form()
    if form.validate_on_submit():
        created = profile_service.upsert_skill(
            profile, form.skill_id.data, form.proficiency.data
        )
        flash("Skill added." if created else "Skill level updated.", "success")
        return redirect(url_for("student.skills"))
    return _render_skills(profile, form)


@student_bp.post("/skills/<int:student_skill_id>/delete")
@role_required(ROLE_STUDENT)
def delete_skill(student_skill_id):
    profile = _profile()
    entry = StudentSkill.query.filter_by(
        id=student_skill_id, student_profile_id=profile.id
    ).first_or_404()
    db.session.delete(entry)
    db.session.commit()
    flash("Skill removed.", "info")
    return redirect(url_for("student.skills"))


@student_bp.get("/careers")
@role_required(ROLE_STUDENT)
def careers():
    """Rank every career for the student. The latest calculation is saved (replacing the old one)."""
    profile = _profile()
    student = engine.load_student(profile)
    results = engine.recommend_for_profile(profile, persist=True)
    return render_template(
        "student/careers.html",
        results=results,
        student=student,
        weights=engine.load_weights(),
        labels=engine.COMPONENT_LABELS,
        completion=profile_service.profile_completion(profile),
    )


@student_bp.get("/careers/<int:career_id>")
@role_required(ROLE_STUDENT)
def career_detail(career_id):
    profile = _profile()
    results = engine.recommend_for_profile(profile)
    result = next((r for r in results if r.career.id == career_id), None)
    if result is None:
        abort(404)
    rank = results.index(result) + 1
    return render_template(
        "student/career_detail.html",
        result=result,
        rank=rank,
        total=len(results),
        salary=engine.format_salary(result.career),
        labels=engine.COMPONENT_LABELS,
        levels=PROFICIENCY_LEVELS,
    )


# ---------------------------------------------------------------------------------------
# Jobs and internships
# ---------------------------------------------------------------------------------------
KINDS = "<any(jobs, internships):kind>"


def _filters():
    args = request.args
    return {
        "q": args.get("q", "").strip()[:100],
        "category": args.get("category", ""),
        "location": args.get("location", ""),
        "experience": args.get("experience", ""),
        "job_type": args.get("type", ""),
    }


@student_bp.get(f"/{KINDS}")
@role_required(ROLE_STUDENT)
def browse(kind):
    filters = _filters()
    page = request.args.get("page", 1, type=int) or 1
    results = listing_service.search(kind, page=page, **filters)
    profile = _profile()
    column = Application.job_id if kind == "jobs" else Application.internship_id
    applied_ids = {
        listing_id
        for (listing_id,) in db.session.query(column).filter(
            Application.student_profile_id == profile.id, column.isnot(None)
        )
    }
    query_args = {
        ("type" if key == "job_type" else key): value
        for key, value in filters.items()
        if value
    }
    live_jobs = []
    if kind == "jobs" and filters["q"]:
        from app.services import adzuna

        live_jobs = adzuna.search_live_jobs(query=filters["q"], limit=4)

    return render_template(
        "student/browse.html",
        kind=kind,
        results=results,
        filters=filters,
        options=listing_service.filter_options(kind),
        query_args=query_args,
        applied_ids=applied_ids,
        live_jobs=live_jobs,
    )


def _public_listing_or_404(kind, listing_id):
    listing = listing_service.get_public_listing(kind, listing_id)
    if listing is None:
        abort(404)
    return listing


def _render_listing(kind, listing, form):
    profile = _profile()
    existing = application_service.existing_application(profile, kind, listing.id)
    built_cv = cv_service.build_cv_data(
        current_user, profile, cv_service.get_resume(profile)
    )
    return render_template(
        "student/listing_detail.html",
        kind=kind,
        listing=listing,
        form=form,
        application=existing,
        has_built_cv=built_cv.has_content,
    )


@student_bp.get(f"/{KINDS}/<int:listing_id>")
@role_required(ROLE_STUDENT)
def listing_detail(kind, listing_id):
    return _render_listing(kind, _public_listing_or_404(kind, listing_id), ApplyForm())


@student_bp.post(f"/{KINDS}/<int:listing_id>/apply")
@role_required(ROLE_STUDENT)
def apply(kind, listing_id):
    listing = _public_listing_or_404(kind, listing_id)
    form = ApplyForm()
    if not form.validate_on_submit():
        return _render_listing(kind, listing, form)
    try:
        application_service.apply(
            _profile(),
            kind,
            listing,
            form.cover_note.data,
            form.cv.data,
            current_app.config["UPLOAD_FOLDER"],
            use_built_cv=bool(form.use_built_cv.data),
        )
    except (application_service.ApplicationError, UploadError) as error:
        flash(str(error), "danger")
        return redirect(
            url_for("student.listing_detail", kind=kind, listing_id=listing_id)
        )
    flash("Application sent. You can follow its status here.", "success")
    return redirect(url_for("student.applications"))


@student_bp.get("/applications")
@role_required(ROLE_STUDENT)
def applications():
    return render_template(
        "student/applications.html",
        applications=application_service.student_applications(_profile()),
    )


@student_bp.get("/interview")
@role_required(ROLE_STUDENT)
def interview():
    profile = _profile()
    categories = interview_service.list_categories()
    history = interview_service.quiz_history(profile.id)
    return render_template(
        "student/interview.html",
        categories=categories,
        history=history,
    )


@student_bp.route("/interview/quiz", methods=["GET", "POST"])
@role_required(ROLE_STUDENT)
def interview_quiz():
    profile = _profile()
    if request.method == "POST":
        raw_ids = request.form.get("question_ids", "")
        q_ids = [int(x) for x in raw_ids.split(",") if x.strip().isdigit()]
        if not q_ids:
            flash("No quiz questions were submitted.", "warning")
            return redirect(url_for("student.interview"))

        from app.models import InterviewQuestion

        rows = list(
            db.session.execute(
                db.select(InterviewQuestion).where(InterviewQuestion.id.in_(q_ids))
            ).scalars()
        )
        by_id = {r.id: interview_service.parse_question(r) for r in rows}
        questions = [by_id[qid] for qid in q_ids if qid in by_id]

        submitted = {}
        for qid in q_ids:
            val = request.form.get(f"answer_{qid}")
            submitted[qid] = int(val) if val is not None and val.isdigit() else None

        result = interview_service.score_quiz(questions, submitted)
        cat_raw = request.form.get("category_id", "")
        cat_id = int(cat_raw) if cat_raw.isdigit() else None
        interview_service.save_quiz_result(
            profile.id, cat_id, result["score"], result["total_questions"]
        )
        return render_template(
            "student/interview_quiz.html",
            questions=questions,
            result=result,
            category_id=cat_id,
        )

    cat_raw = request.args.get("category_id", "")
    category_id = int(cat_raw) if cat_raw.isdigit() else None
    difficulty = request.args.get("difficulty", "").strip() or None
    count_raw = request.args.get("count", "5")
    count = min(max(int(count_raw) if count_raw.isdigit() else 5, 1), 20)

    questions = interview_service.select_questions(
        category_id=category_id, difficulty=difficulty, limit=count
    )
    if not questions:
        flash("No interview questions matched your filter. Showing all categories.", "info")
        questions = interview_service.select_questions(limit=count)

    return render_template(
        "student/interview_quiz.html",
        questions=questions,
        result=None,
        category_id=category_id,
        question_ids=",".join(str(q["id"]) for q in questions),
    )


@student_bp.post("/interview/ai-quiz")
@role_required(ROLE_STUDENT)
def interview_ai_quiz():
    from app.services import ai_chat

    profile = _profile()
    topic = request.form.get("topic", "Software Engineering").strip() or "Software Engineering"
    difficulty = request.form.get("difficulty", "medium").strip() or "medium"
    count_raw = request.form.get("count", "5")
    count = min(max(int(count_raw) if count_raw.isdigit() else 5, 1), 10)

    questions = ai_chat.generate_ai_interview_questions(
        profile, topic=topic, difficulty=difficulty, count=count
    )
    if not questions:
        flash("AI quiz generation is unavailable right now; showing curated questions instead.", "info")
        questions = interview_service.select_questions(difficulty=difficulty, limit=count)

    return render_template(
        "student/interview_quiz.html",
        questions=questions,
        result=None,
        category_id=None,
        question_ids=",".join(str(q["id"]) for q in questions),
    )


@student_bp.get("/courses")
@role_required(ROLE_STUDENT)
def courses():
    profile = _profile()
    category = request.args.get("category", "").strip() or None
    q = request.args.get("q", "").strip() or None
    items = course_service.list_courses(category=category, q=q)
    enrollments = course_service.student_enrollments(profile.id)
    categories = course_service.list_categories()
    return render_template(
        "student/courses.html",
        courses=items,
        enrollments=enrollments,
        categories=categories,
        selected_category=category,
        q=q or "",
    )


@student_bp.post("/courses/<int:course_id>/enroll")
@role_required(ROLE_STUDENT)
def enroll_course(course_id):
    profile = _profile()
    try:
        course_service.enroll(profile.id, course_id)
        flash("Enrolled in course.", "success")
    except ValueError as err:
        flash(str(err), "danger")
    return redirect(url_for("student.courses"))


@student_bp.post("/courses/<int:course_id>/progress")
@role_required(ROLE_STUDENT)
def course_progress(course_id):
    profile = _profile()
    raw = request.form.get("progress", "0")
    progress = int(raw) if raw.lstrip("-").isdigit() else 0
    try:
        enrollment = course_service.update_progress(profile.id, course_id, progress)
        if enrollment.is_completed:
            flash("Course marked as completed!", "success")
        else:
            flash(f"Progress updated to {enrollment.progress}%.", "info")
    except ValueError as err:
        flash(str(err), "danger")
    return redirect(url_for("student.courses"))
