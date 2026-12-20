"""Run the cumulative, phase-aware CareerGuide verification checks."""

import ast
import importlib
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FAILURES = 0


def report(name: str, passed: bool, reason: str = "") -> None:
    """Print one machine-readable result and keep an overall failure count."""
    global FAILURES
    status = "PASS" if passed else "FAIL"
    suffix = f": {reason}" if reason else ""
    print(f"[{status}] {name}{suffix}")
    if not passed:
        FAILURES += 1


def skip(name: str, reason: str) -> None:
    print(f"[SKIP] {name}: {reason}")


def run_command(
    arguments: list[str], env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        arguments,
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def failure_detail(result: subprocess.CompletedProcess) -> str:
    output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    return output or f"exit code {result.returncode}"


def normalized_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def specification_table_names(spec_text: str) -> set[str]:
    """Extract required tables from the database section of the specification."""
    section_match = re.search(
        r"## 4\. Database.*?(?=\n## 5\.)",
        spec_text,
        re.DOTALL,
    )
    if not section_match:
        return set()

    table_match = re.search(
        r"Tables:(.*?)(?:\n\nRequirements:)",
        section_match.group(0),
        re.DOTALL,
    )
    if not table_match:
        return set()

    tables = set(re.findall(r"`([a-z][a-z0-9_]*)`", table_match.group(1)))
    tables.update(
        {
            "resume_education",
            "resume_experience",
            "resume_projects",
            "resume_certifications",
            "audit_log",
        }
    )
    return tables


def check_requirements_cover_imports() -> tuple[bool, str]:
    requirements = {}
    requirements_path = ROOT / "requirements.txt"
    for line in requirements_path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*([A-Za-z0-9_.-]+)==([^;\s]+)", line)
        if match:
            requirements[normalized_name(match.group(1))] = match.group(2)

    distribution_by_module = {}
    for (
        module_name,
        distributions,
    ) in importlib.metadata.packages_distributions().items():
        for distribution in distributions:
            distribution_by_module.setdefault(module_name, set()).add(distribution)

    standard_library = getattr(sys, "stdlib_module_names", set())
    imported_modules = set()
    syntax_errors = []
    ignored_parts = {
        ".pytest_cache",
        "__pycache__",
        "build",
        "dist",
        "venv",
        ".venv",
    }
    for path in ROOT.rglob("*.py"):
        relative = path.relative_to(ROOT)
        if any(part in ignored_parts for part in relative.parts):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as error:
            syntax_errors.append(f"{relative}: {error}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.update(
                    alias.name.split(".", 1)[0] for alias in node.names
                )
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module.split(".", 1)[0])

    missing_pins = []
    for module_name in sorted(imported_modules):
        if (
            module_name in standard_library
            or (ROOT / module_name).exists()
            or (ROOT / f"{module_name}.py").is_file()
        ):
            continue
        distributions = distribution_by_module.get(module_name, set())
        if not distributions:
            missing_pins.append(f"{module_name}: no installed distribution mapping")
            continue
        if not any(normalized_name(name) in requirements for name in distributions):
            missing_pins.append(f"{module_name}: no exact requirement pin")

    details = []
    if syntax_errors:
        details.extend(syntax_errors)
    if missing_pins:
        details.extend(missing_pins)
    return not details, "; ".join(details)


def verify_environment() -> None:
    version_ok = sys.version_info[:2] == (3, 12)
    report(
        "Python 3.12 virtual environment",
        version_ok and "venv" in str(Path(sys.executable)).lower(),
        f"{sys.version.split()[0]} at {sys.executable}",
    )

    pip_check = run_command([sys.executable, "-m", "pip", "check"])
    report(
        "pip check",
        pip_check.returncode == 0,
        pip_check.stdout.strip() or failure_detail(pip_check),
    )

    imports_ok, import_detail = check_requirements_cover_imports()
    report("requirements pins cover imported packages", imports_ok, import_detail)

    env_file = ROOT / ".env"
    secret_value = ""
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("SECRET_KEY="):
                secret_value = line.split("=", 1)[1].strip().strip("\"'")
                break
    secret_ok = len(secret_value) >= 32 and not any(
        marker in secret_value.lower()
        for marker in ("change-me", "replace-me", "your-secret")
    )
    report(".env has a non-default secret", secret_ok, "secret value not displayed")

    patterns = ("check_*.py", "scratch*", "test.py")
    stray_files = [
        path.name
        for pattern in patterns
        for path in ROOT.glob(pattern)
        if path.is_file()
    ]
    report("no stray root helper files", not stray_files, ", ".join(stray_files))


def verify_structure_and_configuration() -> None:
    required_paths = [
        "app/models",
        "app/forms",
        "app/services",
        "app/routes",
        "app/utils",
        "app/templates/layouts",
        "app/templates/components",
        "app/templates/auth",
        "app/templates/student",
        "app/templates/employer",
        "app/templates/admin",
        "app/templates/public",
        "app/templates/errors",
        "app/templates/pdf",
        "app/static/css",
        "app/static/js",
        "app/static/img",
        "tests/unit",
        "tests/integration",
        "tests/security",
        "data",
        "docs",
        "migrations",
        "uploads",
    ]
    missing_paths = [name for name in required_paths if not (ROOT / name).is_dir()]
    report("Phase 2 folder structure", not missing_paths, ", ".join(missing_paths))

    github_files_ok = (
        (ROOT / ".github" / "copilot-instructions.md").is_file()
        and bool(list((ROOT / ".github" / "instructions").glob("*.instructions.md")))
        and bool(list((ROOT / ".github" / "prompts").glob("*.prompt.md")))
    )
    report(".github project instruction files", github_files_ok)

    compile_result = run_command([sys.executable, "-m", "compileall", "-q", "app"])
    report(
        "compileall app",
        compile_result.returncode == 0,
        failure_detail(compile_result) if compile_result.returncode else "",
    )

    required_documentation = [
        "py -3.12 -m venv venv",
        "venv\\Scripts\\python.exe -m pip install -r requirements.txt",
        "flask db upgrade",
        "seed.py",
        "venv\\Scripts\\python.exe run.py",
        "demo",
    ]
    readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    missing_setup = [
        item for item in required_documentation if item.lower() not in readme
    ]
    report(
        "README setup and demo-account notes",
        not missing_setup,
        ", ".join(missing_setup),
    )

    ruff = run_command([sys.executable, "-m", "ruff", "check", "."])
    report(
        "ruff check",
        ruff.returncode == 0,
        failure_detail(ruff) if ruff.returncode else "",
    )
    black = run_command([sys.executable, "-m", "black", "--check", "."])
    report(
        "black check",
        black.returncode == 0,
        failure_detail(black) if black.returncode else "",
    )


def verify_gitignore() -> None:
    required_ignored_paths = {
        ".env": ".env",
        "instance": "instance/verification.db",
        "uploads": "uploads/verification.txt",
        "logs": "logs/app.log",
        "venv": "venv/pyvenv.cfg",
    }
    ignore_file = ROOT / ".gitignore"
    if not ignore_file.is_file():
        report("gitignore protects local data", False, ".gitignore is missing")
        return

    with tempfile.TemporaryDirectory(prefix="careerguide-ignore-") as directory:
        temp_root = Path(directory)
        shutil.copy2(ignore_file, temp_root / ".gitignore")
        subprocess.run(["git", "init", "-q", str(temp_root)], check=True)
        for file_path in required_ignored_paths.values():
            candidate = temp_root / file_path
            candidate.parent.mkdir(parents=True, exist_ok=True)
            candidate.touch()
        failures = []
        for name, file_path in required_ignored_paths.items():
            result = subprocess.run(
                [
                    "git",
                    "-C",
                    str(temp_root),
                    "check-ignore",
                    "--no-index",
                    "--quiet",
                    file_path,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                failures.append(name)
    report("gitignore protects local data", not failures, ", ".join(failures))


def verify_fresh_database() -> None:
    with tempfile.TemporaryDirectory(prefix="careerguide-db-") as directory:
        scratch = Path(directory)
        database_path = scratch / "verification.sqlite3"
        database_url = f"sqlite:///{database_path.as_posix()}"
        env = os.environ.copy()
        env["DATABASE_URL"] = database_url
        env["FLASK_APP"] = "run.py"

        upgrade = run_command(
            [sys.executable, "-m", "flask", "db", "upgrade"],
            env=env,
        )
        report(
            "fresh temporary database migration",
            upgrade.returncode == 0,
            failure_detail(upgrade) if upgrade.returncode else "",
        )
        if upgrade.returncode:
            for name in (
                "migration drift",
                "model, specification and database table agreement",
                "seed idempotency and sample data",
                "Flask startup and public route",
                "anonymous access guard and custom error pages",
            ):
                skip(name, "fresh database migration failed")
            return

        temp_migrations = scratch / "migrations"
        shutil.copytree(
            ROOT / "migrations",
            temp_migrations,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        initial_revisions = set((temp_migrations / "versions").glob("*.py"))
        migration_check = run_command(
            [
                sys.executable,
                "-m",
                "flask",
                "db",
                "migrate",
                "--directory",
                str(temp_migrations),
                "--message",
                "verification drift check",
            ],
            env=env,
        )
        final_revisions = set((temp_migrations / "versions").glob("*.py"))
        no_drift = (
            migration_check.returncode == 0 and initial_revisions == final_revisions
        )
        report(
            "migration drift",
            no_drift,
            (
                failure_detail(migration_check)
                if migration_check.returncode
                else (
                    (migration_check.stdout.strip() or "no new revision generated")
                    if not no_drift
                    else "no schema changes detected"
                )
            ),
        )

        original_database_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = database_url
        try:
            from app import create_app
            from app.constants import ROLE_ADMIN, ROLE_EMPLOYER, ROLE_STUDENT
            from app.extensions import db
            from app.models import (
                CareerPath,
                CareerPathSkill,
                Course,
                EngineWeight,
                Skill,
                User,
            )
            from app.utils.decorators import role_required

            app = create_app()
            app.config["TESTING"] = False
            import_status = True
            import_error = ""
            import app as app_package

            for module_info in __import__("pkgutil").walk_packages(
                app_package.__path__, app_package.__name__ + "."
            ):
                try:
                    importlib.import_module(module_info.name)
                except Exception as error:
                    import_status = False
                    import_error = f"{module_info.name}: {error}"
                    break
            report("import every application module", import_status, import_error)

            actual_tables = set()
            model_tables = set(db.metadata.tables)
            foreign_keys_without_delete_rule = []
            with app.app_context():
                from sqlalchemy import inspect

                actual_tables = set(inspect(db.engine).get_table_names())
                actual_tables.discard("alembic_version")
                for table in db.metadata.tables.values():
                    for foreign_key in table.foreign_keys:
                        if not foreign_key.ondelete:
                            foreign_keys_without_delete_rule.append(
                                f"{table.name}.{foreign_key.parent.name}"
                            )

            spec_text = (ROOT / "docs" / "SPEC.md").read_text(encoding="utf-8")
            expected_spec_tables = specification_table_names(spec_text)
            table_errors = []
            if actual_tables != model_tables:
                table_errors.append(
                    f"database-only={sorted(actual_tables - model_tables)}; "
                    f"model-only={sorted(model_tables - actual_tables)}"
                )
            if model_tables != expected_spec_tables:
                table_errors.append(
                    f"spec-only={sorted(expected_spec_tables - model_tables)}; "
                    f"model-only={sorted(model_tables - expected_spec_tables)}"
                )
            if foreign_keys_without_delete_rule:
                table_errors.append(
                    f"foreign keys without ondelete={foreign_keys_without_delete_rule}"
                )
            report(
                "model, specification and database table agreement",
                not table_errors,
                "; ".join(table_errors),
            )

            from sqlalchemy import func, select

            def read_row_counts() -> dict[str, int]:
                with app.app_context():
                    db.session.remove()
                    return {
                        table.name: db.session.execute(
                            select(func.count()).select_from(table)
                        ).scalar_one()
                        for table in db.metadata.tables.values()
                    }

            seed_first = run_command([sys.executable, "seed.py"], env=env)
            first_counts = read_row_counts() if seed_first.returncode == 0 else {}
            seed_second = run_command([sys.executable, "seed.py"], env=env)
            second_counts = read_row_counts() if seed_second.returncode == 0 else {}
            seed_ok = (
                seed_first.returncode == 0
                and seed_second.returncode == 0
                and first_counts == second_counts
            )
            seed_reason = ""
            if not seed_ok:
                if seed_first.returncode or seed_second.returncode:
                    seed_reason = failure_detail(
                        seed_first if seed_first.returncode else seed_second
                    )
                else:
                    seed_reason = "row counts changed between seed runs"

            with app.app_context():
                role_counts = {
                    ROLE_ADMIN: User.query.filter_by(role=ROLE_ADMIN).count(),
                    ROLE_EMPLOYER: User.query.filter_by(role=ROLE_EMPLOYER).count(),
                    ROLE_STUDENT: User.query.filter_by(role=ROLE_STUDENT).count(),
                }
                demo_passwords = {
                    "admin@careerguide.local": "Admin@123",
                    "tech@careerguide.local": "Employer@123",
                    "business@careerguide.local": "Employer@123",
                    "student1@careerguide.local": "Student@123",
                    "student2@careerguide.local": "Student@123",
                    "student3@careerguide.local": "Student@123",
                }
                users = {user.email: user for user in User.query.all()}
                passwords_hashed = all(
                    email in users
                    and users[email].password_hash != password
                    and users[email].check_password(password)
                    for email, password in demo_passwords.items()
                )

                skills = Skill.query.all()
                soft_skills = [skill for skill in skills if skill.category == "soft"]
                categorized_skills = all(
                    skill.category in {"technical", "soft"} for skill in skills
                )
                careers = CareerPath.query.all()
                career_requirements_ok = bool(careers)
                for career in careers:
                    links = db.session.execute(
                        db.select(CareerPathSkill, Skill)
                        .join(Skill, CareerPathSkill.skill_id == Skill.id)
                        .where(CareerPathSkill.career_path_id == career.id)
                    ).all()
                    soft_required = sum(skill.category == "soft" for _, skill in links)
                    if (
                        len(links) < 6
                        or soft_required not in (1, 2)
                        or any(
                            link.weight is None or link.weight <= 0 for link, _ in links
                        )
                    ):
                        career_requirements_ok = False
                        break

                engine_weights = [weight.weight for weight in EngineWeight.query.all()]
                weights_ok = (
                    len(engine_weights) == 5 and abs(sum(engine_weights) - 1.0) < 1e-8
                )
                courses_ok = Course.query.count() >= 20
                demo_documented = (
                    "demo" in (ROOT / "README.md").read_text(encoding="utf-8").lower()
                )
                seed_targets_ok = (
                    len(skills) >= 40
                    and len(soft_skills) >= 8
                    and categorized_skills
                    and len(careers) >= 12
                    and career_requirements_ok
                    and weights_ok
                    and courses_ok
                    and role_counts
                    == {
                        ROLE_ADMIN: 1,
                        ROLE_EMPLOYER: 2,
                        ROLE_STUDENT: 3,
                    }
                    and passwords_hashed
                    and demo_documented
                )
                if not seed_targets_ok:
                    seed_reason = (
                        f"users={role_counts}; skills={len(skills)}, "
                        f"soft={len(soft_skills)}, careers={len(careers)}, "
                        f"courses={Course.query.count()}, weights={len(engine_weights)}"
                    )
                    seed_ok = False
                elif not seed_reason:
                    seed_reason = (
                        f"{len(skills)} skills, {len(careers)} careers, "
                        f"{Course.query.count()} courses; 6 demo accounts"
                    )
            report("seed idempotency and sample data", seed_ok, seed_reason)

            protected_view = role_required(ROLE_STUDENT)(lambda: "protected")
            app.add_url_rule(
                "/__verify/protected",
                endpoint="verify_protected",
                view_func=protected_view,
            )

            def server_error():
                raise RuntimeError("verification-only diagnostic")

            app.add_url_rule(
                "/__verify/server-error",
                endpoint="verify_server_error",
                view_func=server_error,
            )

            public_ok = False
            guard_ok = False
            error_pages_ok = False
            log_ok = False
            with app.test_client() as client:
                home = client.get("/")
                public_ok = home.status_code == 200 and b"CareerGuide" in home.data
                report(
                    "Flask startup and public route",
                    public_ok,
                    f"GET / returned {home.status_code}",
                )

                protected_response = client.get("/__verify/protected")
                guard_ok = protected_response.status_code in {302, 401, 403}
                report(
                    "anonymous access guard",
                    guard_ok,
                    f"protected route returned {protected_response.status_code}",
                )

                not_found = client.get("/__verify/missing")
                internal_error = client.get("/__verify/server-error")
                error_pages_ok = (
                    not_found.status_code == 404
                    and b"404" in not_found.data
                    and internal_error.status_code == 500
                    and b"Temporary problem" in internal_error.data
                    and b"verification-only diagnostic" not in internal_error.data
                    and b"Traceback" not in internal_error.data
                )
                log_path = Path(app.config["LOG_FOLDER"]) / "app.log"
                log_ok = (
                    log_path.is_file()
                    and "verification-only diagnostic"
                    in log_path.read_text(encoding="utf-8")
                )
            report("custom 404/500 pages hide diagnostics", error_pages_ok)
            report("application errors are written to logs/app.log", log_ok)
        except Exception as error:
            report(
                "fresh database model and seed audit",
                False,
                f"{type(error).__name__}: {error}",
            )
        finally:
            local_app = locals().get("app")
            local_db = locals().get("db")
            if local_app is not None and local_db is not None:
                with local_app.app_context():
                    local_db.session.remove()
                    local_db.engine.dispose()
            if original_database_url is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = original_database_url


def verify_tests_and_coverage() -> None:
    pytest_result = run_command([sys.executable, "-m", "pytest", "-q"])
    report(
        "python -m pytest",
        pytest_result.returncode == 0,
        failure_detail(pytest_result) if pytest_result.returncode else "",
    )
    if pytest_result.stdout:
        print(pytest_result.stdout.rstrip())
    if pytest_result.stderr:
        print(pytest_result.stderr.rstrip())

    coverage_run = run_command(
        [sys.executable, "-m", "coverage", "run", "-m", "pytest", "-q"]
    )
    coverage_report = (
        run_command([sys.executable, "-m", "coverage", "report", "-m"])
        if coverage_run.returncode == 0
        else None
    )
    coverage_ok = (
        coverage_run.returncode == 0
        and coverage_report is not None
        and coverage_report.returncode == 0
    )
    report(
        "coverage run and coverage report",
        coverage_ok,
        (
            failure_detail(coverage_run)
            if coverage_run.returncode
            else (
                failure_detail(coverage_report)
                if coverage_report and coverage_report.returncode
                else ""
            )
        ),
    )
    if coverage_run.stdout:
        print(coverage_run.stdout.rstrip())
    if coverage_report and coverage_report.stdout:
        print(coverage_report.stdout.rstrip())


def main() -> int:
    os.chdir(ROOT)
    verify_environment()
    verify_structure_and_configuration()
    verify_gitignore()
    verify_fresh_database()
    verify_tests_and_coverage()
    if FAILURES:
        print(f"[FAIL] verification summary: {FAILURES} check(s) failed")
        return 1
    print("[PASS] verification summary: no failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
