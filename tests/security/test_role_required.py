import pytest

from app.constants import ROLE_ADMIN, ROLE_STUDENT
from app.extensions import db
from app.models import User
from app.utils.decorators import role_required


def _register_student_route(app):
    @role_required(ROLE_STUDENT)
    def student_only():
        return "student-only content"

    app.add_url_rule(
        "/_test/student-only",
        endpoint="test_student_only",
        view_func=student_only,
    )


def _add_user(app, role):
    with app.app_context():
        user = User(name="Test Account", email=f"{role}@example.com", role=role)
        user.set_password("TestPassword123!")
        db.session.add(user)
        db.session.commit()
        return user.id


def _authenticate(client, user_id):
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def test_role_required_redirects_anonymous_user_to_public_page(app, client):
    _register_student_route(app)

    response = client.get("/_test/student-only")

    assert response.status_code == 302
    assert response.headers["Location"].startswith("/")


def test_role_required_blocks_wrong_role_with_custom_forbidden_page(app, client):
    _register_student_route(app)
    admin_id = _add_user(app, ROLE_ADMIN)
    _authenticate(client, admin_id)

    response = client.get("/_test/student-only")

    assert response.status_code == 403
    assert b"You do not have access to this page." in response.data


def test_role_required_allows_the_expected_role(app, client):
    _register_student_route(app)
    student_id = _add_user(app, ROLE_STUDENT)
    _authenticate(client, student_id)

    response = client.get("/_test/student-only")

    assert response.status_code == 200
    assert response.data == b"student-only content"


def test_role_required_rejects_empty_role_list():
    with pytest.raises(ValueError, match="At least one role must be supplied"):
        role_required()
