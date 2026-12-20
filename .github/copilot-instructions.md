# CareerGuide: Copilot instructions (always on)

CareerGuide is an AI-assisted career guidance and job finder web app: a Software Engineering semester project by an IT student (Karachi, Pakistan). The code must be readable enough for the student to explain every file in a viva. Prefer simple, clear code over clever code.

Full requirements: `docs/SPEC.md`. Phase plan: `docs/ROADMAP.md`. Current progress: `PROJECT_STATE.md`. Read the relevant file before starting any task.

## Working rules
1. Work ONE phase at a time from `docs/ROADMAP.md`. When a phase is finished, update `PROJECT_STATE.md`, then STOP and wait for the user to say "Continue".
2. Write complete, working code. No `...rest of code`, no placeholders, no TODOs in finished features.
3. Never reference a file, function, model, column, route or template that does not exist yet. Check the repo first. If something is needed later, add it to `PROJECT_STATE.md`.
4. Run things yourself when you can: start the app, run `pytest`, and report real results. Never say "tested" or "working" for something you did not run. List what you could not verify.
5. Reuse existing helpers and services. Do not duplicate logic.
6. Stay inside the stack below. Ask before adding a dependency.
7. Be honest. The recommendation engine is rule-based and must be labelled so in the UI. No fake AI results or fake statistics. Seed data must be labelled "sample data".
8. After each phase, give: files created/changed, how to run, a manual test checklist, known issues.
9. Briefly (3-6 lines) explain design choices that matter for the viva.

## Stack (fixed)
- Python 3.11+, Flask (app factory + Blueprints), Jinja2
- Flask-SQLAlchemy, Flask-Migrate, Flask-Login, Flask-WTF (CSRF), Flask-Limiter
- SQLite by default; MySQL optional through `DATABASE_URL` (PyMySQL). Models must work on both.
- Bootstrap 5, Font Awesome, Chart.js, vanilla JS (ES6+). No React/Vue.
- ReportLab for CV PDFs. `requests` for external APIs. python-dotenv for config.
- pytest + pytest-flask + coverage. ruff + black.
- Windows 11, VS Code, virtual environment `venv`. App runs at http://127.0.0.1:5000/

## Architecture
- App factory `create_app()` in `app/__init__.py`; extensions in `app/extensions.py`.
- Blueprints: `auth`, `main`, `student`, `employer`, `admin` (`api` is stretch).
- Keep routes thin. Business logic lives in `app/services/` (recommendation, jobs, applications, cv, quiz, notifications, api_client). Models in `app/models/`, forms in `app/forms/`, helpers in `app/utils/`.
- Templates: `base.html` + role layouts + reusable macros. No copy-pasted HTML blocks.
- Uploads live outside `static/` and are served only through an authorized route.

## Conventions
- Tables: plural snake_case (`users`, `student_profiles`). FKs: `<singular>_id`. Timestamps: `created_at`, `updated_at`.
- Session/user fields: `current_user.id`, `current_user.role`. Roles: `ROLE_STUDENT`, `ROLE_EMPLOYER`, `ROLE_ADMIN` in `app/constants.py` (also statuses, job types, experience levels).
- Endpoints named like `student.dashboard`. URLs under `/auth`, `/student`, `/employer`, `/admin`.
- PEP 8, type hints and docstrings on service functions. Flash categories: success, danger, warning, info.

## Security (apply to every change)
- Passwords hashed (Werkzeug). Never log passwords or tokens.
- ORM or bound parameters only. Never build SQL with string formatting.
- CSRF on every state-changing form. Delete actions use POST.
- Jinja autoescape stays on. Never use `|safe` on user content.
- `@role_required` on EVERY protected route, plus ownership checks (a student cannot open another student's data; an employer sees only applicants of their own jobs).
- Uploads: extension whitelist, MIME/magic check, size limit, `secure_filename`, random names.
- Rate-limit login and password reset. Generic error messages to users; details go to `logs/app.log`.
- Secrets only in `.env` (git-ignored). Provide `.env.example`. Admin is created by CLI (`flask create-admin`), never by a public page.

## External APIs
All optional with a fallback to local data. Use `app/services/api_client.py` (timeout, max 2 retries, DB cache with TTL). Verify each free API's current terms and limits before coding against it. Never scrape websites. The optional LLM (flag `ENABLE_LLM`) only rephrases the rule-based explanation, and the app works without it.

## Testing
- Unit tests for services (engine, quiz scoring, profile completion). Integration tests for routes.
- Security tests: every role/route pair, missing CSRF, SQL-injection strings, XSS payloads, bad uploads, IDOR attempts.
- Use in-memory SQLite in tests. Every new feature ships with tests.
