from app.extensions import db
from app.utils.time import utc_now


class Job(db.Model):
    __tablename__ = "jobs"

    id = db.Column(db.Integer, primary_key=True)
    employer_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("employer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    title = db.Column(db.String(150), nullable=False, index=True)
    category = db.Column(db.String(100), index=True)
    location = db.Column(db.String(100), index=True)
    description = db.Column(db.Text, nullable=False)
    requirements = db.Column(db.Text)
    job_type = db.Column(db.String(30), nullable=False)
    experience_level = db.Column(db.String(30))
    salary_min = db.Column(db.Integer)
    salary_max = db.Column(db.Integer)
    source = db.Column(db.String(30), nullable=False, default="seed")
    apply_url = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    employer_profile = db.relationship("EmployerProfile")
    applications = db.relationship(
        "Application", back_populates="job", cascade="all, delete-orphan"
    )


class Internship(db.Model):
    __tablename__ = "internships"

    id = db.Column(db.Integer, primary_key=True)
    employer_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("employer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    title = db.Column(db.String(150), nullable=False, index=True)
    category = db.Column(db.String(100), index=True)
    location = db.Column(db.String(100), index=True)
    description = db.Column(db.Text, nullable=False)
    requirements = db.Column(db.Text)
    duration_months = db.Column(db.Integer)
    stipend = db.Column(db.Integer)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    employer_profile = db.relationship("EmployerProfile")
    applications = db.relationship(
        "Application", back_populates="internship", cascade="all, delete-orphan"
    )


class Application(db.Model):
    """A student's application to ONE job or ONE internship (never both)."""

    __tablename__ = "applications"
    __table_args__ = (
        db.UniqueConstraint(
            "student_profile_id", "job_id", name="uq_student_job_application"
        ),
        db.UniqueConstraint(
            "student_profile_id",
            "internship_id",
            name="uq_student_internship_application",
        ),
        db.CheckConstraint(
            "(job_id IS NOT NULL AND internship_id IS NULL) "
            "OR (job_id IS NULL AND internship_id IS NOT NULL)",
            name="ck_application_exactly_one_listing",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"))
    internship_id = db.Column(
        db.Integer, db.ForeignKey("internships.id", ondelete="CASCADE"), index=True
    )
    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="SET NULL"))
    cv_filename = db.Column(db.String(64))  # random stored name inside uploads/cvs
    cv_original_name = db.Column(db.String(150))  # sanitised name shown to people
    cover_note = db.Column(db.Text)
    status = db.Column(db.String(30), nullable=False, default="pending", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    student_profile = db.relationship("StudentProfile")
    job = db.relationship("Job", back_populates="applications")
    internship = db.relationship("Internship", back_populates="applications")

    @property
    def listing(self):
        return self.job or self.internship

    @property
    def kind(self) -> str:
        return "jobs" if self.job_id else "internships"
