import pytest

from app import create_app
from app.config import TestingConfig
from app.extensions import db


@pytest.fixture
def app(tmp_path):
    app = create_app(TestingConfig)
    # Tests must never write into the real uploads folder.
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    """Create a user directly in the test database and return its id."""
    from app.models import EmployerProfile, StudentProfile, User

    def _make(
        email,
        role="student",
        password="Passw0rd123",
        verified=True,
        active=True,
        name="Test User",
    ):
        user = User(
            name=name, email=email, role=role, is_verified=verified, is_active=active
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        if role == "student":
            db.session.add(StudentProfile(user_id=user.id))
        elif role == "employer":
            db.session.add(
                EmployerProfile(user_id=user.id, company_name="Test Company")
            )
        db.session.commit()
        return user.id

    return _make


@pytest.fixture
def login(client):
    def _login(email, password="Passw0rd123", **kwargs):
        return client.post(
            "/auth/login", data={"email": email, "password": password}, **kwargs
        )

    return _login


@pytest.fixture
def make_skills(app):
    """Create technical and soft skills; returns {name: id}."""
    from app.models import Skill

    def _make(
        technical=("Python", "SQL", "HTML", "Git"), soft=("Communication", "Teamwork")
    ):
        ids = {}
        for name in technical:
            skill = Skill(name=name, category="technical")
            db.session.add(skill)
            db.session.flush()
            ids[name] = skill.id
        for name in soft:
            skill = Skill(name=name, category="soft")
            db.session.add(skill)
            db.session.flush()
            ids[name] = skill.id
        db.session.commit()
        return ids

    return _make


@pytest.fixture
def image_bytes():
    """Create image bytes of a given format with Pillow."""
    import io

    from PIL import Image

    def _make(fmt="PNG", size=(64, 48)):
        buffer = io.BytesIO()
        Image.new("RGB", size, (30, 100, 200)).save(buffer, fmt)
        return buffer.getvalue()

    return _make


@pytest.fixture
def seeded(app, monkeypatch):
    """Load the real sample data (careers, skills, courses, demo accounts) into the test database.

    Password hashing is made cheap here only to keep the test suite fast; the tests that check
    real password hashing call `seed(app)` directly and are not affected.
    """
    import app.models.user as user_module
    from werkzeug.security import generate_password_hash

    from seed import seed

    monkeypatch.setattr(
        user_module,
        "generate_password_hash",
        lambda password: generate_password_hash(password, method="pbkdf2:sha256:1000"),
    )
    seed(app)
    return app


@pytest.fixture
def make_listing(app):
    """Create a job or internship owned by an existing employer user."""
    from app.models import EmployerProfile, Internship, Job

    def _make(employer_user_id, kind="jobs", **overrides):
        profile = EmployerProfile.query.filter_by(user_id=employer_user_id).one()
        common = dict(
            employer_profile_id=profile.id,
            title="Test Role",
            category="Technology",
            location="Karachi",
            description="Sample listing. A role that is described well enough to pass validation.",
        )
        if kind == "jobs":
            listing = Job(
                **common,
                job_type="full-time",
                experience_level="entry",
                source="employer",
            )
        else:
            listing = Internship(**common, duration_months=3, stipend=20000)
        for key, value in overrides.items():
            setattr(listing, key, value)
        db.session.add(listing)
        db.session.commit()
        return listing

    return _make


@pytest.fixture
def pdf_bytes():
    return b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture
def docx_bytes():
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


@pytest.fixture
def make_application(app):
    """Create an application (and the student who made it) to an existing listing."""
    from app.models import Application, StudentProfile

    def _make(
        listing,
        kind="jobs",
        student_email=None,
        student_name="Sara Student",
        status="pending",
        **profile_fields,
    ):
        from app.models import User

        email = student_email or f"student{User.query.count()}@example.com"
        user = User(name=student_name, email=email, role="student", is_verified=True)
        user.set_password("Passw0rd123")
        db.session.add(user)
        db.session.flush()
        profile = StudentProfile(user_id=user.id, **profile_fields)
        db.session.add(profile)
        db.session.flush()
        application = Application(
            student_profile_id=profile.id,
            status=status,
            cover_note="Please consider me.",
        )
        if kind == "jobs":
            application.job_id = listing.id
        else:
            application.internship_id = listing.id
        db.session.add(application)
        db.session.commit()
        return application

    return _make
