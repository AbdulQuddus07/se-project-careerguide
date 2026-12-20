from app.extensions import db
from app.utils.time import utc_now


class EmployerProfile(db.Model):
    __tablename__ = "employer_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    company_name = db.Column(db.String(150), nullable=False)
    industry = db.Column(db.String(150))
    description = db.Column(db.Text)
    website = db.Column(db.String(255))
    city = db.Column(db.String(100))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    user = db.relationship(
        "User", backref=db.backref("employer_profile", uselist=False)
    )
