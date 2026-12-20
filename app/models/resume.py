from app.extensions import db
from app.utils.time import utc_now


class Resume(db.Model):
    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    title = db.Column(db.String(150), nullable=False)
    summary = db.Column(db.Text)
    pdf_path = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    student_profile = db.relationship("StudentProfile")
    education = db.relationship(
        "ResumeEducation",
        cascade="all, delete-orphan",
        order_by="ResumeEducation.end_year.desc()",
    )
    experience = db.relationship(
        "ResumeExperience", cascade="all, delete-orphan", order_by="ResumeExperience.id"
    )
    projects = db.relationship(
        "ResumeProject", cascade="all, delete-orphan", order_by="ResumeProject.id"
    )
    certifications = db.relationship(
        "ResumeCertification",
        cascade="all, delete-orphan",
        order_by="ResumeCertification.id",
    )


class ResumeEducation(db.Model):
    __tablename__ = "resume_education"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    institution = db.Column(db.String(150), nullable=False)
    degree = db.Column(db.String(150), nullable=False)
    start_year = db.Column(db.Integer)
    end_year = db.Column(db.Integer)


class ResumeExperience(db.Model):
    __tablename__ = "resume_experience"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    organization = db.Column(db.String(150), nullable=False)
    position = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    start_date = db.Column(db.String(30))
    end_date = db.Column(db.String(30))


class ResumeProject(db.Model):
    __tablename__ = "resume_projects"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    link = db.Column(db.String(255))


class ResumeCertification(db.Model):
    __tablename__ = "resume_certifications"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    name = db.Column(db.String(150), nullable=False)
    issuer = db.Column(db.String(150))
    year = db.Column(db.Integer)
