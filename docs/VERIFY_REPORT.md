# Phase 1 Verification Report

Date: 2026-12-13  
Phase verified: 1  
Iterations used: 5 of 5

## Summary

| Check | Status | Result |
|---|---|---|
| 1. Python, pip, package pins | PASS | Python 3.12.10; `pip check` clean; install succeeded; all direct third-party imports have exact pins. |
| 2. Fresh migration and drift | PASS | Temporary SQLite database upgraded; `flask db migrate` reported no changes and created no revision. |
| 3. Tables and ERD | PASS | Fresh database has all 27 specification tables; models, foreign keys and ERD agree. |
| 4. Seed repeatability and demo accounts | PASS | Two seed runs had identical row counts; 1 admin, 2 employers and 3 students; passwords hashed and validated; README marks them demo-only. |
| 5. Seed data targets | PASS | 62 skills (53 technical, 9 soft), 13 careers, 104 weighted skill links, 5 weights summing to 1.00, and 21 sample-labelled external course links. |
| 6. UTC timestamps | PASS | One shared timezone-aware `utc_now()` is used for model `created_at` and `updated_at` defaults/on-update; no `datetime.utcnow()` remains in `app/`. |
| 7. App startup and root route | PASS | Flask test client returned 200; live app returned HTTP 200 with the Phase 1 skeleton response. |
| 8. Pytest | PASS | `venv\Scripts\python.exe -m pytest -v`: 13 passed, 10 warnings. |
| 9. Helper cleanup and ignore rules | PASS | Removed root `check_db.py`; `.env` and `instance/` ignore rules verified using a temporary Git repository. |
| 10. VS Code configuration | PASS | Interpreter, pytest/pythonpath configuration, and all three requested tasks parse and pass configuration tests. |

`docs/VERIFY.md` was not present, so no additional document-specific checklist applied.

## Initial failures and fixes

- Direct imports of Alembic, SQLAlchemy and Werkzeug lacked exact requirement pins. Added pins matching the installed project environment; `pip install -r requirements.txt` and the import audit pass.
- The ERD omitted model tables and several foreign-key relationships. Reconciled it with all tables and foreign keys; an automated metadata/spec/ERD test passes.
- The sample course list had only 3 entries. Expanded it to 21 external links, all identified as sample data; added course coverage tests.
- Model timestamp defaults used deprecated `datetime.utcnow()`. Replaced them with the shared `app.utils.time.utc_now()` helper and added a test that checks every model timestamp default and update hook.
- `seed.py` did not synchronize old sample career-skill links/courses and did not refresh existing demo passwords/engine weights. It now synchronizes sample data; regression tests cover stale rows, account hashes and default weights.
- Demo credentials were missing from the README. Added a “local demonstration only” credential table and a test.
- A root `check_db.py` helper was present and VS Code configuration was absent. Removed the helper, added `.vscode/settings.json`, `.vscode/tasks.json`, and `pytest.ini`, with tests for their configuration.
- Early audit attempts had verifier-only errors (a row serialization issue, an ERD variable typo, an inaccurate identity assertion for SQLAlchemy’s wrapped callable, a missing test import, and a PowerShell JSON comparison issue). Corrected the checks and reran the full verification; these were not application failures.

## Seed counts from final fresh database

| Table/data | Count or value |
|---|---:|
| Users | 6 (1 admin, 2 employers, 3 students) |
| Skills | 62 (53 technical, 9 soft; 0 uncategorized) |
| Career paths | 13 |
| Career-path skill requirements | 104 |
| Courses | 21 |
| Engine weights | 5; total 1.00 |

The second seed run produced the same row counts as the first.

## Remaining limitations

- The workspace does not contain Git metadata. Ignore patterns were validated with `git check-ignore` in a temporary Git repository, but existing tracked-file status could not be inspected.
- Course URLs point to external providers. Current availability, pricing, and access conditions were not checked; CareerGuide does not host the course content.
- Browser appearance and future-phase pages are not implemented or visually tested in Phase 1.
- The development configuration still emits Flask-Limiter's in-memory-storage warning.

## Manual browser checks

- Open `http://127.0.0.1:5000/` and confirm the page displays “CareerGuide Phase 1 - application skeleton.”
- Optionally open one external course link and check the provider's current availability and terms.

## Real pytest output

Command:

```powershell
venv\Scripts\python.exe -m pytest -v
```

Final run:

```text
tests/test_app.py::test_app_starts PASSED
tests/test_app.py::test_user_password_hashing PASSED
tests/test_phase1_verification.py::test_seeded_demo_accounts_are_demo_only_and_passwords_are_hashed PASSED
tests/test_phase1_verification.py::test_seeded_engine_weights_have_expected_values_and_sum_to_one PASSED
tests/test_phase1_verification.py::test_seeded_courses_are_sample_labeled_and_number_at_least_twenty PASSED
tests/test_phase1_verification.py::test_seed_removes_obsolete_sample_courses PASSED
tests/test_phase1_verification.py::test_seed_removes_obsolete_career_skill_links PASSED
tests/test_phase1_verification.py::test_models_match_specification_and_erd_tables_and_foreign_keys PASSED
tests/test_phase1_verification.py::test_utc_now_is_timezone_aware_and_shared_by_model_timestamps PASSED
tests/test_phase1_verification.py::test_every_direct_third_party_import_has_an_exact_requirement_pin PASSED
tests/test_phase1_verification.py::test_vscode_settings_and_tasks_use_the_project_venv PASSED
tests/test_phase1_verification.py::test_no_root_check_helper_scripts_remain PASSED
tests/test_seed_data.py::test_seeded_skills_and_career_requirements_are_complete_and_idempotent PASSED
====================== 13 passed, 10 warnings in 40.12s =======================
```

All 10 warnings are Flask-Limiter's development-only in-memory storage warning.
