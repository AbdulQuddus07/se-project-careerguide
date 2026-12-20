from app.extensions import db
from app.utils.time import utc_now


class Skill(db.Model):
    __tablename__ = "skills"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)
    category = db.Column(db.String(30), nullable=False)
    is_sample_data = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class StudentSkill(db.Model):
    __tablename__ = "student_skills"
    __table_args__ = (
        db.UniqueConstraint("student_profile_id", "skill_id", name="uq_student_skill"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    skill_id = db.Column(
        db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False
    )
    proficiency = db.Column(db.Integer, nullable=False)


class CareerCategory(db.Model):
    __tablename__ = "career_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class CareerPath(db.Model):
    __tablename__ = "career_paths"

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(
        db.Integer, db.ForeignKey("career_categories.id", ondelete="SET NULL")
    )
    title = db.Column(db.String(150), unique=True, nullable=False, index=True)
    description = db.Column(db.Text)
    sample_salary_min = db.Column(db.Integer)
    sample_salary_max = db.Column(db.Integer)
    is_sample_data = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class CareerPathSkill(db.Model):
    __tablename__ = "career_path_skills"
    __table_args__ = (
        db.UniqueConstraint("career_path_id", "skill_id", name="uq_career_path_skill"),
    )

    id = db.Column(db.Integer, primary_key=True)
    career_path_id = db.Column(
        db.Integer, db.ForeignKey("career_paths.id", ondelete="CASCADE"), nullable=False
    )
    skill_id = db.Column(
        db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False
    )
    weight = db.Column(db.Float, nullable=False, default=1.0)
    required_level = db.Column(db.Integer, nullable=False, default=3)


class CareerRecommendation(db.Model):
    __tablename__ = "career_recommendations"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    career_path_id = db.Column(
        db.Integer, db.ForeignKey("career_paths.id", ondelete="CASCADE"), nullable=False
    )
    match_percentage = db.Column(db.Float, nullable=False)
    explanation = db.Column(db.Text)
    matched_skills = db.Column(db.Text)
    missing_skills = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
