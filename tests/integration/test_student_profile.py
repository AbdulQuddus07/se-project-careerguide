import io
import re
from pathlib import Path

from app.extensions import db
from app.models import CareerCategory, Education, StudentProfile, StudentSkill, User


def _student(client, login, make_user, email="stu@example.com"):
    user_id = make_user(email)
    login(email)
    return user_id, StudentProfile.query.filter_by(user_id=user_id).one()


def _upload(client, data, name="me.png", url="/student/profile/photo"):
    return client.post(
        url,
        data={"photo": (io.BytesIO(data), name)},
        content_type="multipart/form-data",
    )


def test_profile_page_shows_account_details(client, login, make_user):
    _student(client, login, make_user)
    response = client.get("/student/profile")

    assert response.status_code == 200
    assert (
        b"stu@example.com" in response.data and b"Profile completion" in response.data
    )


def test_saving_the_profile_updates_user_and_profile(client, login, make_user):
    user_id, profile = _student(client, login, make_user)
    db.session.add(CareerCategory(name="Software Development"))
    db.session.commit()

    response = client.post(
        "/student/profile",
        data={
            "name": "New Name",
            "phone": "+92 300 1234567",
            "university": "FAST",
            "degree": "BSCS",
            "preferred_field": "Software Development",
            "interests": "AI,  web , ai",
            "experience": "None yet",
        },
    )

    assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(User, user_id).name == "New Name"
    profile = StudentProfile.query.filter_by(user_id=user_id).one()
    assert profile.phone == "+92 300 1234567" and profile.university == "FAST"
    assert profile.preferred_field == "Software Development"
    assert profile.interests == "AI, web"


def test_invalid_phone_and_unknown_field_are_not_saved(client, login, make_user):
    user_id, _ = _student(client, login, make_user)
    response = client.post(
        "/student/profile",
        data={
            "name": "Valid Name",
            "phone": "call me maybe",
            "preferred_field": "Not A Real Field",
        },
    )

    assert response.status_code == 200
    assert b"Enter a valid phone number." in response.data
    db.session.expire_all()
    assert StudentProfile.query.filter_by(user_id=user_id).one().phone is None
    assert db.session.get(User, user_id).name != "Valid Name"


def test_html_in_profile_fields_is_escaped(client, login, make_user):
    _student(client, login, make_user)
    client.post(
        "/student/profile",
        data={
            "name": "Mallory",
            "university": "<script>alert(1)</script>",
            "interests": "<b>bold</b>",
            "experience": "<img src=x onerror=alert(1)>",
        },
    )
    page = client.get("/student/profile").data

    assert b"<script>alert(1)</script>" not in page
    assert b"<img src=x" not in page
    assert b"&lt;script&gt;" in page


def test_education_can_be_added_and_removed(client, login, make_user):
    _, profile = _student(client, login, make_user)
    response = client.post(
        "/student/profile/education",
        data={
            "institution": "NED University",
            "degree": "BS Software Engineering",
            "start_year": "2022",
            "end_year": "2026",
        },
    )
    assert response.status_code == 302
    entry = Education.query.filter_by(student_profile_id=profile.id).one()
    assert b"NED University" in client.get("/student/profile").data

    assert (
        client.post(f"/student/profile/education/{entry.id}/delete").status_code == 302
    )
    assert Education.query.filter_by(student_profile_id=profile.id).count() == 0


def test_education_end_year_before_start_year_is_rejected(client, login, make_user):
    _, profile = _student(client, login, make_user)
    response = client.post(
        "/student/profile/education",
        data={
            "institution": "X",
            "degree": "Y",
            "start_year": "2026",
            "end_year": "2020",
        },
    )

    assert response.status_code == 200 and b"End year cannot be before" in response.data
    assert Education.query.filter_by(student_profile_id=profile.id).count() == 0


def test_skills_page_lists_catalogue_in_groups(client, login, make_user, make_skills):
    make_skills()
    _student(client, login, make_user)
    page = client.get("/student/skills").data.decode()

    assert "Technical skills" in page and "Soft skills" in page
    assert "Python" in page and "Communication" in page


def test_skill_is_added_then_level_updated_then_removed(
    client, login, make_user, make_skills
):
    skills = make_skills()
    _, profile = _student(client, login, make_user)

    client.post(
        "/student/skills", data={"skill_id": skills["Python"], "proficiency": "2"}
    )
    client.post(
        "/student/skills", data={"skill_id": skills["Python"], "proficiency": "5"}
    )
    rows = StudentSkill.query.filter_by(student_profile_id=profile.id).all()
    assert len(rows) == 1 and rows[0].proficiency == 5

    assert client.post(f"/student/skills/{rows[0].id}/delete").status_code == 302
    assert StudentSkill.query.filter_by(student_profile_id=profile.id).count() == 0


def test_unknown_skill_or_level_is_rejected(client, login, make_user, make_skills):
    make_skills()
    _, profile = _student(client, login, make_user)
    client.post("/student/skills", data={"skill_id": "99999", "proficiency": "3"})
    client.post("/student/skills", data={"skill_id": "1", "proficiency": "9"})

    assert StudentSkill.query.filter_by(student_profile_id=profile.id).count() == 0


def test_photo_upload_replace_serve_and_remove(
    client, login, make_user, image_bytes, app
):
    _, profile = _student(client, login, make_user)
    folder = Path(app.config["UPLOAD_FOLDER"]) / "profiles"

    assert _upload(client, image_bytes("PNG")).status_code == 302
    db.session.expire_all()
    first = db.session.get(StudentProfile, profile.id).photo_path
    assert first and (folder / first).exists()
    served = client.get("/student/profile/photo")
    assert served.status_code == 200 and served.mimetype == "image/jpeg"

    _upload(client, image_bytes("JPEG"), "second.jpg")
    db.session.expire_all()
    second = db.session.get(StudentProfile, profile.id).photo_path
    assert (
        second != first and (folder / second).exists() and not (folder / first).exists()
    )

    assert client.post("/student/profile/photo/delete").status_code == 302
    db.session.expire_all()
    assert db.session.get(StudentProfile, profile.id).photo_path is None
    assert not (folder / second).exists()
    assert client.get("/student/profile/photo").status_code == 404


def test_dashboard_progress_follows_profile_changes(client, login, make_user):
    _student(client, login, make_user)
    assert re.search(rb"<strong>0%</strong>", client.get("/student/dashboard").data)

    client.post(
        "/student/profile",
        data={
            "name": "Test User",
            "phone": "03001234567",
            "university": "FAST",
            "degree": "BSCS",
        },
    )
    page = client.get("/student/dashboard").data
    assert re.search(rb"<strong>30%</strong>", page)
    assert b"Phone number" not in page.split(b"Still to add:")[1]
