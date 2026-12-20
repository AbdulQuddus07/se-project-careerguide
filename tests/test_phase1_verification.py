import ast
import importlib.metadata
import json
import re
import sys
from pathlib import Path

from app.extensions import db
from app.models import CareerPath, CareerPathSkill, Course, EngineWeight, Skill, User
from app.utils.time import utc_now
from seed import seed


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_seeded_demo_accounts_are_demo_only_and_passwords_are_hashed(app):
    seed(app)

    users = db.session.execute(db.select(User)).scalars().all()
    assert len(users) == 6
    assert {user.role for user in users} == {"admin", "employer", "student"}
    assert sum(user.role == "admin" for user in users) == 1
    assert sum(user.role == "employer" for user in users) == 2
    assert sum(user.role == "student" for user in users) == 3

    demo_passwords = {
        "admin@careerguide.local": "Admin@123",
        "tech@careerguide.local": "Employer@123",
        "business@careerguide.local": "Employer@123",
        "student1@careerguide.local": "Student@123",
        "student2@careerguide.local": "Student@123",
        "student3@careerguide.local": "Student@123",
    }
    for user in users:
        password = demo_passwords[user.email]
        assert user.password_hash != password
        assert user.check_password(password)

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8").lower()
    assert "local demonstration only" in readme
    assert all(email in readme for email in demo_passwords)


def test_seeded_engine_weights_have_expected_values_and_sum_to_one(app):
    seed(app)

    weights = {
        item.name: item.weight
        for item in db.session.execute(db.select(EngineWeight)).scalars()
    }
    assert weights == {
        "skill_match": 0.50,
        "interest_match": 0.20,
        "degree_relevance": 0.15,
        "soft_skill_match": 0.10,
        "preferred_field_match": 0.05,
    }
    assert round(sum(weights.values()), 2) == 1.00


def test_seeded_courses_are_sample_labeled_and_number_at_least_twenty(app):
    seed(app)

    courses = db.session.execute(db.select(Course)).scalars().all()
    assert len(courses) >= 20
    assert all(course.url.startswith("https://") for course in courses)
    assert all(course.category for course in courses)
    assert all(course.description.startswith("Sample data.") for course in courses)


def test_seed_removes_obsolete_sample_courses(app):
    seed(app)
    original_count = db.session.scalar(db.select(db.func.count()).select_from(Course))
    db.session.add(
        Course(
            title="Obsolete Sample Course",
            provider="Sample Provider",
            url="https://example.com/obsolete",
            description="Sample data. Obsolete course used by the seed test.",
            category="Sample",
        )
    )
    db.session.commit()

    seed(app)

    assert (
        db.session.scalar(db.select(db.func.count()).select_from(Course))
        == original_count
    )
    assert (
        db.session.execute(
            db.select(Course).where(Course.title == "Obsolete Sample Course")
        ).scalar_one_or_none()
        is None
    )


def test_seed_removes_obsolete_career_skill_links(app):
    seed(app)
    career = db.session.execute(
        db.select(CareerPath).where(CareerPath.title == "Software Developer")
    ).scalar_one()
    existing_skill_ids = set(
        db.session.execute(
            db.select(CareerPathSkill.skill_id).where(
                CareerPathSkill.career_path_id == career.id
            )
        ).scalars()
    )
    stale_skill = (
        db.session.execute(db.select(Skill).where(Skill.id.not_in(existing_skill_ids)))
        .scalars()
        .first()
    )
    stale_link = CareerPathSkill(
        career_path_id=career.id,
        skill_id=stale_skill.id,
        weight=0.5,
        required_level=2,
    )
    db.session.add(stale_link)
    db.session.commit()

    seed(app)

    assert (
        db.session.execute(
            db.select(CareerPathSkill).where(
                CareerPathSkill.career_path_id == career.id,
                CareerPathSkill.skill_id == stale_skill.id,
            )
        ).scalar_one_or_none()
        is None
    )


def test_models_match_specification_and_erd_tables_and_foreign_keys(app):
    spec = (PROJECT_ROOT / "docs" / "SPEC.md").read_text(encoding="utf-8")
    database_section = spec.split("## 4. Database", 1)[1].split("## 5.", 1)[0]
    table_line = next(
        line for line in database_section.splitlines() if line.startswith("Tables:")
    )
    spec_tables = set(re.findall(r"`([a-z_]+)`", table_line))
    spec_tables.update(
        {
            "resume_education",
            "resume_experience",
            "resume_projects",
            "resume_certifications",
        }
    )
    model_tables = set(db.metadata.tables)
    assert model_tables == spec_tables

    erd = (PROJECT_ROOT / "docs" / "ERD.mmd").read_text(encoding="utf-8")
    erd_tables = {
        match.lower()
        for match in re.findall(r"^\s{4}([A-Z][A-Z_]+)\s+\{", erd, flags=re.MULTILINE)
    }
    assert erd_tables == model_tables

    relationship_pairs = set()
    for line in erd.splitlines():
        if "--" in line and ":" in line:
            entities = line.split(":", 1)[0].split()
            relationship_pairs.add(frozenset((entities[0], entities[2])))

    for table in db.metadata.tables.values():
        for foreign_key in table.foreign_keys:
            assert (
                frozenset((table.name.upper(), foreign_key.column.table.name.upper()))
                in relationship_pairs
            )


def test_utc_now_is_timezone_aware_and_shared_by_model_timestamps(app):
    value = utc_now()
    assert value.tzinfo is not None
    assert value.utcoffset().total_seconds() == 0

    def uses_utc_now(callable_value):
        if callable_value is utc_now:
            return True
        closure = getattr(callable_value, "__closure__", None) or ()
        return any(cell.cell_contents is utc_now for cell in closure)

    for table in db.metadata.tables.values():
        for column in table.columns:
            if column.name in {"created_at", "updated_at"}:
                assert uses_utc_now(column.default.arg)
                if column.name == "updated_at":
                    assert uses_utc_now(column.onupdate.arg)


def test_every_direct_third_party_import_has_an_exact_requirement_pin():
    package_distributions = importlib.metadata.packages_distributions()
    standard_library = set(sys.stdlib_module_names)
    local_modules = {"app", "migrations", "run", "seed", "tests", "tools"}
    imported_modules = set()
    source_files = [
        *(PROJECT_ROOT / "app").rglob("*.py"),
        *(PROJECT_ROOT / "tests").rglob("*.py"),
        *(PROJECT_ROOT / "migrations").rglob("*.py"),
        PROJECT_ROOT / "run.py",
        PROJECT_ROOT / "seed.py",
    ]

    for source_file in source_files:
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.update(
                    alias.name.split(".", 1)[0] for alias in node.names
                )
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module.split(".", 1)[0])

    requirements = {}
    for line in (
        (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    ):
        match = re.match(r"\s*([A-Za-z0-9_.-]+)==([^\s;]+)", line)
        if match:
            normalized = re.sub(r"[-_.]+", "-", match.group(1)).lower()
            requirements[normalized] = match.group(2)

    for module in imported_modules - standard_library - local_modules:
        distributions = package_distributions.get(module, [])
        assert distributions, f"No installed distribution found for import {module!r}"
        for distribution in distributions:
            normalized = re.sub(r"[-_.]+", "-", distribution).lower()
            assert (
                normalized in requirements
            ), f"{distribution} is missing from requirements.txt"
            assert requirements[normalized], f"{distribution} is not version-pinned"


def test_vscode_settings_and_tasks_use_the_project_venv():
    settings = json.loads(
        (PROJECT_ROOT / ".vscode" / "settings.json").read_text(encoding="utf-8")
    )
    tasks = json.loads(
        (PROJECT_ROOT / ".vscode" / "tasks.json").read_text(encoding="utf-8")
    )
    pytest_config = (PROJECT_ROOT / "pytest.ini").read_text(encoding="utf-8")

    assert settings["python.defaultInterpreterPath"] == (
        "${workspaceFolder}\\venv\\Scripts\\python.exe"
    )
    assert settings["python.testing.pytestEnabled"] is True
    assert settings["python.analysis.extraPaths"] == ["."]
    assert "pythonpath = ." in pytest_config
    assert {task["label"] for task in tasks["tasks"]} == {
        "Run tests",
        "Upgrade database",
        "Seed database",
    }
    assert all(
        task["command"].endswith("\\venv\\Scripts\\python.exe")
        for task in tasks["tasks"]
    )


def test_no_root_check_helper_scripts_remain():
    assert list(PROJECT_ROOT.glob("check_*.py")) == []
