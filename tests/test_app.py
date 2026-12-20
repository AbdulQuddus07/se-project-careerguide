from app.models import User
from app.extensions import db
from app.constants import ROLE_STUDENT


def test_app_starts(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"CareerGuide" in response.data


def test_user_password_hashing(app):
    with app.app_context():
        user = User(name="Test Student", email="test@example.com", role=ROLE_STUDENT)
        user.set_password("StrongPass123!")
        db.session.add(user)
        db.session.commit()

        assert user.password_hash != "StrongPass123!"
        assert user.check_password("StrongPass123!") is True
        assert user.check_password("wrong-password") is False
