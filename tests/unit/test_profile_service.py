import io
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import Education, StudentProfile, StudentSkill, User
from app.services import profile as svc
from app.utils.uploads import UploadError, delete_profile_photo, save_profile_photo


def _storage(data, name="photo.png"):
    return FileStorage(stream=io.BytesIO(data), filename=name)


def _profile(make_user):
    user_id = make_user("svc@example.com")
    return StudentProfile.query.filter_by(user_id=user_id).one()


def test_normalize_interests_trims_dedupes_and_limits():
    assert svc.normalize_interests("AI,  web ,ai;Security") == "AI, web, Security"
    assert svc.normalize_interests("") == ""
    assert svc.normalize_interests(None) == ""
    assert (
        len(
            svc.normalize_interests(",".join(f"topic{i}" for i in range(30))).split(
                ", "
            )
        )
        == 10
    )
    assert len(svc.normalize_interests("x" * 200)) == 40


def test_completion_is_zero_for_an_empty_profile(make_user):
    result = svc.profile_completion(_profile(make_user))

    assert result["percent"] == 0 and len(result["missing"]) == 10


def test_completion_counts_each_item_as_ten_points(make_user, make_skills):
    profile = _profile(make_user)
    skills = make_skills()
    profile.phone, profile.university, profile.degree = "0300 1234567", "FAST", "BSCS"
    db.session.commit()
    assert svc.profile_completion(profile)["percent"] == 30

    profile.interests, profile.preferred_field, profile.experience = (
        "web",
        "Design",
        "None yet",
    )
    db.session.add(
        Education(student_profile_id=profile.id, institution="FAST", degree="BSCS")
    )
    db.session.commit()
    assert svc.profile_completion(profile)["percent"] == 70

    for name in ("Python", "SQL"):
        svc.upsert_skill(profile, skills[name], 3)
    assert (
        svc.profile_completion(profile)["percent"] == 70
    )  # two technical skills are not enough
    svc.upsert_skill(profile, skills["HTML"], 3)
    assert svc.profile_completion(profile)["percent"] == 80
    svc.upsert_skill(profile, skills["Communication"], 4)
    profile.photo_path = "x.jpg"
    db.session.commit()
    result = svc.profile_completion(profile)
    assert result["percent"] == 100 and result["missing"] == []


def test_upsert_skill_updates_instead_of_duplicating(make_user, make_skills):
    profile = _profile(make_user)
    python_id = make_skills()["Python"]

    assert svc.upsert_skill(profile, python_id, 2) is True
    assert svc.upsert_skill(profile, python_id, 5) is False
    rows = StudentSkill.query.filter_by(student_profile_id=profile.id).all()
    assert len(rows) == 1 and rows[0].proficiency == 5


def test_skills_are_grouped_by_category(make_user, make_skills):
    profile = _profile(make_user)
    skills = make_skills()
    svc.upsert_skill(profile, skills["Python"], 3)
    svc.upsert_skill(profile, skills["Teamwork"], 3)
    grouped = svc.skills_by_category(profile)

    assert [s.name for _, s in grouped["technical"]] == ["Python"]
    assert [s.name for _, s in grouped["soft"]] == ["Teamwork"]


def test_valid_photo_is_reencoded_as_small_random_jpeg(tmp_path, image_bytes):
    name = save_profile_photo(_storage(image_bytes("PNG", (1200, 900))), tmp_path)

    stored = Path(tmp_path) / "profiles" / name
    assert name.endswith(".jpg") and len(name) == 36
    with Image.open(stored) as image:
        assert image.format == "JPEG" and max(image.size) <= 400


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_allowed_formats_are_accepted(tmp_path, image_bytes, fmt):
    assert save_profile_photo(_storage(image_bytes(fmt)), tmp_path)


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"<?php echo 'hacked'; ?>",
        b"just some text pretending to be a picture",
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    ],
)
def test_non_images_are_rejected_whatever_the_filename(tmp_path, payload):
    with pytest.raises(UploadError):
        save_profile_photo(_storage(payload, "me.png"), tmp_path)
    assert list(Path(tmp_path).rglob("*.jpg")) == []  # nothing was stored


def test_gif_and_oversized_and_huge_dimension_images_are_rejected(
    tmp_path, image_bytes
):
    with pytest.raises(UploadError, match="Only JPG"):
        save_profile_photo(_storage(image_bytes("GIF")), tmp_path)
    with pytest.raises(UploadError, match="smaller than 2 MB"):
        save_profile_photo(
            _storage(b"\x89PNG" + b"0" * (2 * 1024 * 1024 + 10)), tmp_path
        )
    buffer = io.BytesIO()
    Image.new("1", (6000, 6000)).save(buffer, "PNG")  # tiny file, 36 million pixels
    with pytest.raises(UploadError, match="too large"):
        save_profile_photo(_storage(buffer.getvalue()), tmp_path)


def test_delete_photo_cannot_escape_the_upload_folder(tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("keep me")
    (tmp_path / "uploads").mkdir()

    delete_profile_photo("../secret.txt", tmp_path / "uploads")

    assert outside.exists()


def test_user_model_is_untouched_by_profile_helpers(make_user):
    profile = _profile(make_user)
    assert (
        svc.get_or_create_profile(db.session.get(User, profile.user_id)).id
        == profile.id
    )
