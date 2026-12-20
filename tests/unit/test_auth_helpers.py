from app.models import User
from app.routes.auth import hash_reset_token, safe_next_url


def test_safe_next_url_accepts_only_local_paths():
    assert safe_next_url("/student/dashboard") == "/student/dashboard"
    for bad in (
        None,
        "",
        "https://evil.com",
        "//evil.com",
        "javascript:alert(1)",
        "dashboard",
    ):
        assert safe_next_url(bad) is None


def test_reset_token_hash_is_stable_and_not_the_token():
    assert hash_reset_token("abc") == hash_reset_token("abc")
    assert hash_reset_token("abc") != "abc" and len(hash_reset_token("abc")) == 64


def test_create_admin_command(app):
    runner = app.test_cli_runner()
    args = [
        "create-admin",
        "--name",
        "Boss",
        "--email",
        "Boss@Example.com",
        "--password",
        "Str0ngPass99",
    ]
    result = runner.invoke(args=args)

    assert result.exit_code == 0, result.output
    admin = User.query.filter_by(email="boss@example.com").one()
    assert admin.role == "admin" and admin.check_password("Str0ngPass99")
    assert runner.invoke(args=args).exit_code != 0  # duplicate email refused
