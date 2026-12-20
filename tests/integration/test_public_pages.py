from pathlib import Path

from flask import render_template


def test_landing_page_has_public_sections_and_transparent_recommendations(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Build a career path around" in response.data
    assert b'id="features"' in response.data
    assert b'id="how-it-works"' in response.data
    assert b'id="get-started"' in response.data
    assert b"transparent rule-based scoring algorithm" in response.data


def test_flash_messages_render_as_escaped_accessible_toasts(client):
    with client.session_transaction() as session:
        session["_flashes"] = [
            ("success", "Profile saved."),
            ("danger", "<script>alert(1)</script>"),
        ]

    response = client.get("/")

    assert b"Profile saved." in response.data
    assert b'role="status"' in response.data
    assert b'role="alert"' in response.data
    assert b"&lt;script&gt;alert(1)&lt;/script&gt;" in response.data
    assert b"<script>alert(1)</script>" not in response.data


def test_role_layouts_render_without_future_route_references(app):
    templates = {
        "layouts/student.html": b"Student workspace",
        "layouts/employer.html": b"Employer workspace",
        "layouts/admin.html": b"Admin workspace",
    }

    with app.test_request_context("/"):
        for template, expected_text in templates.items():
            response = render_template(template)
            assert expected_text.decode() in response
            assert "Workspace home" in response


def test_not_found_page_uses_custom_template(client):
    response = client.get("/route-that-does-not-exist")

    assert response.status_code == 404
    assert b"404" in response.data
    assert b"We could not find that page." in response.data


def test_server_error_page_is_generic_and_logged(app, client):
    app.config["PROPAGATE_EXCEPTIONS"] = False

    def raise_server_error():
        raise RuntimeError("private diagnostic detail")

    app.add_url_rule(
        "/_test/server-error",
        endpoint="test_server_error",
        view_func=raise_server_error,
    )
    response = client.get("/_test/server-error")

    assert response.status_code == 500
    assert b"Temporary problem" in response.data
    assert b"private diagnostic detail" not in response.data
    assert b"Traceback" not in response.data
    with (Path(app.config["LOG_FOLDER"]) / "app.log").open(
        encoding="utf-8"
    ) as log_file:
        assert "private diagnostic detail" in log_file.read()
