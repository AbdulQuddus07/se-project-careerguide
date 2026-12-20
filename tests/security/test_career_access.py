import pytest

CAREER_PAGES = ["/student/careers", "/student/careers/1"]


@pytest.mark.parametrize("path", CAREER_PAGES)
def test_anonymous_visitors_are_sent_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 302 and "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("role", ["employer", "admin"])
@pytest.mark.parametrize("path", CAREER_PAGES)
def test_other_roles_are_forbidden(client, login, make_user, role, path):
    make_user(f"{role}@example.com", role=role)
    login(f"{role}@example.com")

    assert client.get(path).status_code == 403


@pytest.mark.parametrize("path", CAREER_PAGES)
def test_career_pages_are_read_only(client, login, make_user, path):
    make_user("s@example.com")
    login("s@example.com")

    assert client.post(path).status_code == 405
    assert client.delete(path).status_code == 405


def test_admin_weights_cannot_be_changed_without_a_csrf_token():
    from app import create_app
    from app.config import TestingConfig
    from app.extensions import db
    from app.models import EngineWeight, User

    class CsrfOn(TestingConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfOn)
    with app.app_context():
        db.create_all()
        admin = User(
            name="Admin", email="csrf-admin@example.com", role="admin", is_verified=True
        )
        admin.set_password("Passw0rd123")
        db.session.add_all([admin, EngineWeight(name="skill_match", weight=0.5)])
        db.session.commit()
        client = app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(admin.id)
            session["_fresh"] = True
        assert client.get("/admin/engine-weights").status_code == 200
        response = client.post(
            "/admin/engine-weights",
            data={
                "skill_match": "1",
                "interest_match": "0",
                "degree_relevance": "0",
                "soft_skill_match": "0",
                "preferred_field_match": "0",
            },
        )
        assert response.status_code == 400
        assert EngineWeight.query.filter_by(name="skill_match").one().weight == 0.5
        db.session.remove()
        db.drop_all()
