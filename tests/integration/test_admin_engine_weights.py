import json

import pytest

from app.extensions import db
from app.models import AuditLog, EngineWeight
from app.services import recommendation as engine

NEW = {
    "skill_match": "0.40",
    "interest_match": "0.25",
    "degree_relevance": "0.15",
    "soft_skill_match": "0.10",
    "preferred_field_match": "0.10",
}


def _admin(client, login, make_user):
    make_user("boss@example.com", role="admin")
    login("boss@example.com")


def _stored():
    return {w.name: w.weight for w in EngineWeight.query.all()}


def test_admin_sees_the_current_weights(seeded, client, login, make_user):
    _admin(client, login, make_user)
    page = client.get("/admin/engine-weights").data.decode()

    assert "Scoring weights" in page and 'value="0.5"' in page


def test_valid_weights_are_saved_and_audited(seeded, client, login, make_user):
    _admin(client, login, make_user)
    response = client.post("/admin/engine-weights", data=NEW)

    assert response.status_code == 302
    assert _stored() == {k: float(v) for k, v in NEW.items()}
    entry = AuditLog.query.filter_by(action="engine_weights_updated").one()
    details = json.loads(entry.details)
    assert (
        details["before"]["skill_match"] == 0.5
        and details["after"]["skill_match"] == 0.4
    )
    assert engine.load_weights()["interest_match"] == pytest.approx(
        0.25
    )  # the engine uses them at once


def test_weights_that_do_not_add_up_to_one_are_rejected(
    seeded, client, login, make_user
):
    _admin(client, login, make_user)
    response = client.post("/admin/engine-weights", data={**NEW, "skill_match": "0.90"})

    assert response.status_code == 200 and b"must add up to 1.00" in response.data
    assert _stored()["skill_match"] == 0.5 and AuditLog.query.count() == 0


@pytest.mark.parametrize("bad", ["-0.1", "1.5", "abc", ""])
def test_out_of_range_or_invalid_weights_are_rejected(
    seeded, client, login, make_user, bad
):
    _admin(client, login, make_user)
    response = client.post("/admin/engine-weights", data={**NEW, "interest_match": bad})

    assert response.status_code == 200
    assert _stored()["interest_match"] == 0.2


def test_a_weight_of_zero_is_allowed(seeded, client, login, make_user):
    _admin(client, login, make_user)
    zero = {
        "skill_match": "0.60",
        "interest_match": "0.20",
        "degree_relevance": "0.10",
        "soft_skill_match": "0.10",
        "preferred_field_match": "0",
    }

    assert client.post("/admin/engine-weights", data=zero).status_code == 302
    assert _stored()["preferred_field_match"] == 0.0


def test_only_admins_can_open_or_change_the_weights(seeded, client, login, make_user):
    assert client.get("/admin/engine-weights").status_code == 302  # anonymous -> login
    for role in ("student", "employer"):
        make_user(f"{role}@example.com", role=role)
        client.post("/auth/logout")
        login(f"{role}@example.com")
        assert client.get("/admin/engine-weights").status_code == 403
        assert client.post("/admin/engine-weights", data=NEW).status_code == 403
    assert _stored()["skill_match"] == 0.5


def test_tuned_weights_change_a_students_results(seeded, make_user):
    from app.models import Skill, StudentProfile, StudentSkill

    user_id = make_user("tune@example.com")
    profile = StudentProfile.query.filter_by(user_id=user_id).one()
    profile.preferred_field = "Design"
    db.session.add(
        StudentSkill(
            student_profile_id=profile.id,
            skill_id=Skill.query.filter_by(name="Python").one().id,
            proficiency=5,
        )
    )
    db.session.commit()
    before = {r.career.title: r.percent for r in engine.recommend_for_profile(profile)}

    for w in EngineWeight.query.all():
        w.weight = 0.9 if w.name == "preferred_field_match" else 0.025
    db.session.commit()
    after = {r.career.title: r.percent for r in engine.recommend_for_profile(profile)}

    assert (
        after["UI/UX Designer"] > before["UI/UX Designer"] + 50
    )  # preferred field now dominates
