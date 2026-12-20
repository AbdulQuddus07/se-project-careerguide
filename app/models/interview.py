from app.extensions import db
from app.utils.time import utc_now


class InterviewQuestion(db.Model):
    __tablename__ = "interview_questions"

    id = db.Column(db.Integer, primary_key=True)
    career_category_id = db.Column(
        db.Integer, db.ForeignKey("career_categories.id", ondelete="SET NULL")
    )
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text)
    difficulty = db.Column(db.String(20), nullable=False, default="medium")
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class QuizResult(db.Model):
    __tablename__ = "quiz_results"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    career_category_id = db.Column(
        db.Integer, db.ForeignKey("career_categories.id", ondelete="SET NULL")
    )
    score = db.Column(db.Float, nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
