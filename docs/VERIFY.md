# CareerGuide: Phase Verification Checklist

Use this checklist after each phase or verification fix.

**How the user runs it:** send Copilot (Agent mode) this one message, after any phase or any fix:

> Read docs/VERIFY.md and run the verification loop for the current phase. Fix what fails, re-check, and repeat until everything passes or you hit the loop limit. Write the result to docs/VERIFY_REPORT.md. Do not start the next phase.

The user does not paste outputs. You (the agent) run the commands, read the real output, and decide.

---

## 1. Loop protocol (follow exactly)

1. Read `.github/copilot-instructions.md`, `docs/SPEC.md`, `docs/ROADMAP.md` and `PROJECT_STATE.md`. Find the **current phase** (the last completed phase in `PROJECT_STATE.md`).
2. Create `tools/verify_project.py` if it does not exist (see section 12). Keep it updated as phases add features. It runs the automatable checks and prints `PASS`, `FAIL` or `SKIP` for each, with a reason.
3. Run every check in sections 3 to 11 that applies to the current phase and every earlier phase. Run commands for real, in the project's `venv` (`venv\Scripts\python`). Do not guess results.
4. Make a list of every `FAIL` and every `MISSING` item.
5. If the list is empty, go to step 8.
6. Fix the items with the smallest correct change. Add or update a test for each fix. Never delete or weaken a test to make it pass. Never edit the checklist to hide a failure.
7. Re-run ALL checks from step 3 (a fix can break something else). Repeat steps 4 to 7.
   **Loop limit: 5 iterations.** If items still fail after 5, STOP and report them honestly with the exact error and your best diagnosis. Do not pretend they pass.
8. Write `docs/VERIFY_REPORT.md` (format in section 13) and update `PROJECT_STATE.md` (test status, known issues, seed data to expand).
9. Reply to the user with only: the summary table, the list of anything unresolved, and the **manual checks the user must do in a browser**. Then STOP and wait for "Continue".

### Honesty rules
- Write `PASS` only for a check you actually ran and saw succeed. Write `SKIP` (with reason) for what you cannot run, such as visual layout or email delivery. Write `FAIL` for anything else.
- "No tests ran" is a FAIL, not a pass.
- Do not claim a feature works because the code exists. Prove it with a test or a command.
- Seed data and demo accounts stay labelled as sample data.

### PowerShell rules (the user runs Windows 11 PowerShell)
- Do not use nested-quote one-liners such as `python -c "...\"..."`. Write a small `.py` file instead, run it, and delete it afterwards.
- Use `Select-String` or Python for searching, not `grep`.

---

## 2. Phase map (what must exist by the end of each phase)

Check the current phase and **all earlier phases**. Items for later phases are `SKIP (not yet due)`, never FAIL.

| Phase | Must exist and work |
|---|---|
| 1 | Skeleton, config, models, migration, seed, ERD |
| 2 | Layouts, components, landing page, error pages, `role_required`, helpers |
| 3 | Register (student/employer), login, logout, forgot/reset, `flask create-admin`, rate limiting |
| 4 | Student profile, education, skills, photo upload, completion % |
| 5 | Recommendation engine, results UI, admin weight tuning |
| 6 | Jobs and internships CRUD, browse/search/filter/detail, apply, status, notifications |
| 7 | Employer dashboard, applicant review |
| 8 | CV builder, preview, PDF |
| 9 | Interview prep, quizzes, scoring, history |
| 10 | Courses, progress |
| 11 | Admin dashboard, CRUD for all entities, reports, charts |
| 12 | External API import, cache, optional LLM, email (all with fallback) |
| 13 | Full tests, security tests, test report |
| 14 | Documentation, diagrams, presentation, demo guide, viva Q&A |

Use the "Done when" column of `docs/ROADMAP.md` as the acceptance test for the current phase.

---

## 3. Environment checks (every run)

- [ ] `venv\Scripts\python --version` prints **3.12.x**. If 3.14, tell the user to recreate the venv with `py -3.12 -m venv venv`.
- [ ] `venv\Scripts\python -m pip check` reports no broken requirements.
- [ ] Every package imported anywhere in the code is listed in `requirements.txt` with a pinned version, and `pip install -r requirements.txt` succeeds from scratch.
- [ ] `.env` exists (copied from `.env.example`) with a non-default `SECRET_KEY`. `.env` is in `.gitignore`.
- [ ] No stray helper files left in the project root (`check_db.py`, `check_counts.py`, `check_skills.py`, `test.py`, scratch files). Delete them.

## 4. Repository structure checks

- [ ] Folders match section 8 of `docs/SPEC.md` for the current phase: `app/{models,forms,services,routes,utils,templates,static}` (as due), `tests/{unit,integration,security}`, `data/`, `docs/`, `migrations/`, `uploads/` (outside `static/`).
- [ ] `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md` and `.github/prompts/*.prompt.md` are present.
- [ ] No file references a module, function, route, template or table that does not exist (run `python -m compileall app` and import every module; run the app and hit every route listed in `PROJECT_STATE.md`).
- [ ] No duplicated helper logic; shared code lives in `utils/` or `services/`.
- [ ] `ruff check .` passes (or list the findings); `black --check .` passes.

## 5. Database checks

- [ ] On a **fresh** database (delete a copy of `instance/careerguide.db`, set `DATABASE_URL` to a temp file), `flask db upgrade` completes with no errors.
- [ ] `flask db migrate` produces **no new changes** (models and migrations agree). If it does, create the migration.
- [ ] Table list equals the models and the tables listed in `docs/SPEC.md` section 4 (plus the `resume_*` child tables). Print any table missing from either side.
- [ ] Every foreign key has an `ondelete` rule; email is UNIQUE; one application per student per job is UNIQUE; indexes exist on job title, location, category, status.
- [ ] `python seed.py` run **twice** gives identical row counts (no duplicates) and no errors.
- [ ] Demo accounts exist (1 admin, 2 employers, 3 students), passwords are hashed (never plain text), and the demo credentials are documented in `README.md` as demo only.
- [ ] Models work on SQLite; no SQLite-only or MySQL-only syntax (check types, JSON columns, enums).

### Seed data targets (check the ones due by the current phase)

| Table | Target | Due by phase |
|---|---|---|
| skills | 40+, each with a type: `technical` or `soft` (at least 8 soft) | 4 |
| career_paths | 12+ (all careers in SPEC section 5) | 5 |
| career_path_skills | 6+ required skills per career, including 1-2 soft skills, with weights | 5 |
| engine_weights | 5 (skills, interests, degree, soft, preferred) summing to 1.00 | 5 |
| courses | 20+ free-resource links, with difficulty and category | 5 |
| jobs + internships | 10+ sample, varied category/location/experience | 6 |
| interview_questions | 30+ (technical, HR, multiple choice with correct answer + explanation) | 9 |

If a target is due and not met, FAIL it and fix it by extending the seed data (idempotent, labelled sample).

## 6. Application checks

- [ ] `python run.py` starts without traceback or warnings other than the known in-memory rate-limit warning.
- [ ] Using Flask's test client, every public route returns 200 and every protected route returns 302/401/403 when not logged in.
- [ ] Error pages 403, 404 and 500 render the custom templates.
- [ ] `logs/app.log` is written; user-facing errors are generic; no stack traces in HTML responses with `DEBUG=False`.
- [ ] Config comes from environment variables; no secrets in code.

## 7. Test checks

- [ ] `pytest -q` passes. Report the real counts (passed / failed / skipped).
- [ ] `coverage run -m pytest` then `coverage report`: report the total and any service file under 60%.
- [ ] Each phase has tests for its features, including unhappy paths: wrong role, anonymous user, someone else's record, invalid input, bad upload.
- [ ] Tests use an in-memory SQLite database and are independent of the real `instance/` database.
- [ ] Recommendation engine tests (phase 5+) use hand-calculated expected scores.

## 8. Security checks (cumulative)

For every protected route (list them from the route map):
- [ ] `@login_required` and `@role_required(...)` present.
- [ ] Ownership check on single-record routes: another user's id gives 403/404 (IDOR test).
- [ ] POST forms include a CSRF token; a POST without it is rejected (400).
- [ ] Delete and status-change actions use POST.
- [ ] No raw SQL built from user input (search for `execute(f"`, `.format(`, `%` with SQL).
- [ ] No `|safe` on user content in templates; an XSS payload such as `<script>alert(1)</script>` is rendered escaped.
- [ ] Passwords hashed with Werkzeug; password never logged or returned.
- [ ] Login and password reset are rate limited; error messages do not reveal whether an email exists.
- [ ] Session cookie flags set (`HttpOnly`, `SameSite=Lax`, `Secure` in prod); session regenerated on login.
- [ ] Uploads (phase 4+): extension whitelist, MIME/magic check, size limit, random filename, stored outside `static/`, served only through an authorized route; a `.php`/`.exe`/oversized/renamed file is rejected.
- [ ] Admin is created only by `flask create-admin`; there is no public admin registration.
- [ ] `.env`, `instance/`, `uploads/`, `logs/`, `venv/` are git-ignored.

## 9. Feature checks (by phase, run when due)

Verify each with a test or a scripted request, not by reading code:
- **3:** register student and employer; duplicate email rejected; login/logout; wrong password rejected; reset token single-use and expiring; employer cannot post until verified.
- **4:** profile save; skills with proficiency; photo upload valid and invalid; completion % changes correctly.
- **5:** engine returns match %, matched skills, missing skills, courses, explanation; weights change the result; rule-based notice text appears on the results page.
- **6:** job CRUD by owner only; search/filter by title, category, location, experience, type; apply once only; status change creates a notification.
- **7:** employer sees only own applicants; status flow pending, shortlisted, interview, accepted, rejected.
- **8:** CV saves; PDF downloads and contains the entered data.
- **9:** quiz score calculation; correct answers shown; history saved.
- **10:** enroll and mark complete; progress shown.
- **11:** counts on the dashboard equal database counts; CRUD works for every entity; charts receive real data.
- **12:** with the network blocked or the API URL broken, the app still works and shows a friendly message.

## 10. Documentation consistency checks

- [ ] `docs/ERD.mmd` lists every model/table and its relationships (compare automatically against `db.metadata`).
- [ ] `PROJECT_STATE.md` route map, service signatures, seed accounts and known issues match the real code.
- [ ] `docs/ROADMAP.md` lists all 14 phases; no leftover "2-day" or "MVP-only" plan wording (a note saying "no deadline applies" is fine).
- [ ] `README.md` has current Windows 11 setup steps that work from a fresh clone (`py -3.12 -m venv venv`, activate, `pip install -r requirements.txt`, `flask db upgrade`, `python seed.py`, `python run.py`).
- [ ] From phase 14: all diagrams (use case, DFD 0/1, ERD, class, sequence x3, architecture) exist as `.mmd` and match the code.

## 11. Manual checks you cannot do (always list them for the user)

Mark as `SKIP (manual)` and give the user a short step list:
- Pages look right in the browser at desktop and mobile widths.
- Navigation, sidebar and forms feel correct for each role.
- File downloads (PDF) open correctly.
- Email delivery (if configured).

---

## 12. Automation script: `tools/verify_project.py`

Create and maintain this script so the user can also run `python tools/verify_project.py` any time. It must:
- exit with code 0 only if there are no FAILs;
- print one line per check: `[PASS] name`, `[FAIL] name: reason`, or `[SKIP] name: reason`;
- cover at least: Python version, pip check, requirements vs imports, fresh `flask db upgrade`, no pending migration, table list vs models, seed twice with identical counts, seed targets due, app start via test client, protected routes reject anonymous users, `pytest`, `ruff`, stray files, `.gitignore` entries;
- never modify the real `instance/careerguide.db` (use a temporary database for destructive checks);
- grow with each phase (add the new phase's checks when the phase is completed).

## 13. Report format: `docs/VERIFY_REPORT.md`

```
# Verification report
Date: <date>   Phase verified: <n>   Iterations used: <k> of 5

## Summary
| Section | Pass | Fail | Skip |
|---|---|---|---|
| Environment | | | |
| Structure | | | |
| Database | | | |
| Application | | | |
| Tests | | | |
| Security | | | |
| Features | | | |
| Docs | | | |

## Fixed during this run
- <what failed> -> <what changed> -> <test that proves it>

## Still failing (if any)
- <check>: <exact error> -> <diagnosis> -> <what the user must decide or do>

## Manual checks for the user
- [ ] ...

## Test and coverage output
<real pytest and coverage summaries>
```

Final rule: a phase is **complete** only when the report shows zero FAIL for that phase and all earlier phases, and every SKIP has a stated reason. Otherwise say "Phase N is NOT complete" and list why.
