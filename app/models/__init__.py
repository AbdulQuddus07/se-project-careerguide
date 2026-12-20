from app.extensions import db, login_manager

from app.models.user import User
from app.models.profile import StudentProfile, Education
from app.models.career import (
    Skill,
    StudentSkill,
    CareerCategory,
    CareerPath,
    CareerPathSkill,
    CareerRecommendation,
)
from app.models.employer import EmployerProfile
from app.models.jobs import Job, Internship, Application
from app.models.resume import (
    Resume,
    ResumeEducation,
    ResumeExperience,
    ResumeProject,
    ResumeCertification,
)
from app.models.interview import InterviewQuestion, QuizResult
from app.models.course import Course, CourseEnrollment
from app.models.notification import Notification
from app.models.integration import PasswordResetToken, ApiCache, EngineWeight, AuditLog

__all__ = (
    "User",
    "StudentProfile",
    "Education",
    "Skill",
    "StudentSkill",
    "CareerCategory",
    "CareerPath",
    "CareerPathSkill",
    "CareerRecommendation",
    "EmployerProfile",
    "Job",
    "Internship",
    "Application",
    "Resume",
    "ResumeEducation",
    "ResumeExperience",
    "ResumeProject",
    "ResumeCertification",
    "InterviewQuestion",
    "QuizResult",
    "Course",
    "CourseEnrollment",
    "Notification",
    "PasswordResetToken",
    "ApiCache",
    "EngineWeight",
    "AuditLog",
)


@login_manager.user_loader
def load_user(user_id: str):
    return db.session.get(User, int(user_id))


def init_app(app) -> None:
    """Register model layer helpers with the application."""
    login_manager.login_view = "auth.login"
