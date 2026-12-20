import pytest
from flask import render_template_string
from wtforms import Form, StringField, validators
from werkzeug.datastructures import MultiDict

from app import create_app
from app.config import TestingConfig
from app import models
from app.utils.pagination import page_window
from app.utils.roles import role_label
from tools.verify_project import specification_table_names


def test_model_package_exports_all_declared_models():
    assert all(hasattr(models, model_name) for model_name in models.__all__)


def test_verification_script_extracts_specification_tables():
    spec_text = """## 4. Database
Tables: `users`, `resumes` (+ child rows for education/experience/projects/certifications)

Requirements: FKs are explicit.

## 5. Recommendation engine
"""

    assert specification_table_names(spec_text) == {
        "users",
        "resumes",
        "resume_education",
        "resume_experience",
        "resume_projects",
        "resume_certifications",
        "audit_log",
    }


def test_role_label_returns_readable_labels():
    assert role_label("student") == "Student workspace"
    assert role_label("employer") == "Employer workspace"
    assert role_label("admin") == "Admin workspace"
    assert role_label("unknown") == "CareerGuide"


def test_page_window_stays_within_available_pages():
    assert list(page_window(1, 8)) == [1, 2, 3]
    assert list(page_window(4, 8)) == [2, 3, 4, 5, 6]
    assert list(page_window(8, 8)) == [6, 7, 8]
    assert list(page_window(1, 0)) == []


@pytest.mark.parametrize(
    ("page", "total_pages", "radius"),
    [(0, 3, 2), (4, 3, 2), (1, -1, 2), (1, 3, -1)],
)
def test_page_window_rejects_invalid_values(page, total_pages, radius):
    with pytest.raises(ValueError):
        page_window(page, total_pages, radius)


def test_form_field_macro_renders_label_and_inline_error(app):
    class SampleForm(Form):
        name = StringField("Full name", [validators.DataRequired()])

    form = SampleForm(MultiDict({"name": ""}))
    assert form.validate() is False
    with app.test_request_context("/"):
        rendered = render_template_string(
            "{% from 'components/forms.html' import form_field %}"
            "{{ form_field(form.name, 'Enter your name') }}",
            form=form,
        )

    assert "Full name" in rendered
    assert "Enter your name" in rendered
    assert "is-invalid" in rendered
    assert "This field is required." in rendered


def test_table_macro_escapes_cells_and_renders_empty_state(app):
    with app.test_request_context("/"):
        rendered = render_template_string(
            "{% from 'components/tables.html' import data_table %}"
            "{{ data_table(['Name'], rows, 'No entries yet') }}",
            rows=[["<script>alert(1)</script>"]],
        )
        empty = render_template_string(
            "{% from 'components/tables.html' import data_table %}"
            "{{ data_table(['Name'], [], 'No entries yet') }}"
        )

    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "<script>alert(1)</script>" not in rendered
    assert "No entries yet" in empty


def test_card_macros_render_stat_and_empty_state_content(app):
    with app.test_request_context("/"):
        rendered = render_template_string(
            "{% from 'components/cards.html' import stat_card, empty_state %}"
            "{{ stat_card('Applications', 4, 'Updated today') }}"
            "{{ empty_state('No matches yet', 'Add skills to see career paths.') }}"
        )

    assert "Applications" in rendered
    assert ">4<" in rendered
    assert "Updated today" in rendered
    assert "No matches yet" in rendered
    assert "Add skills to see career paths." in rendered


def test_pagination_macro_builds_valid_page_links(app):
    with app.test_request_context("/"):
        rendered = render_template_string(
            "{% from 'components/pagination.html' import pagination with context %}"
            "{{ pagination(2, 4, 'main.index', {'q': 'python'}) }}"
        )

    assert 'aria-label="Pagination"' in rendered
    assert 'href="/?page=1&amp;q=python"' in rendered
    assert 'aria-current="page">2</span>' in rendered


def test_app_requires_a_secret_and_sets_session_cookie_flags():
    class MissingSecretConfig(TestingConfig):
        SECRET_KEY = None

    with pytest.raises(RuntimeError, match="SECRET_KEY must be configured"):
        create_app(MissingSecretConfig)

    app = create_app(TestingConfig)
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.config["SESSION_COOKIE_SECURE"] is False
