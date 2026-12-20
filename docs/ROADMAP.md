# CareerGuide: Roadmap

Do ONE phase at a time. Finish with: summary, file list, how to run, real `pytest`
output, manual test checklist, known issues and an updated `PROJECT_STATE.md`. Then stop
and wait for "Continue".

Development runtime: Python 3.12.
Implementation scope: complete Phases 0-14 from the specification without shortening or removing features.

| Phase | Deliverable | Done when |
|---|---|---|
| 0 | Requirements analysis, risks, architecture, dependency checklist (Windows 11), SDLC choice with justification, timeline/Gantt, design system, page list per role, initial `PROJECT_STATE.md`. **No app code.** | User approves |
| 1 | Skeleton, app factory, config, extensions, `requirements.txt`, `.env.example`, `.gitignore`, models + migrations, Mermaid ERD, seed script | `flask db upgrade` and `seed.py` succeed; app starts |
| 2 | Base layouts, components, landing page, error pages, decorators, helpers | Pages render; role guard unit-tested |
| 3 | Auth: student/employer register, login, logout, forgot/reset, `flask create-admin`, rate limiting | Auth tests pass; unauthorized access blocked |
| 4 | Student profile, education, skills, photo upload, completion % | Profile tests pass; bad uploads rejected |
| 5 | Recommendation engine + results UI + admin weight tuning | Engine tests match hand calculations |
| 6 | Jobs and internships: employer CRUD, student browse/search/filter/detail, apply, status tracking, notifications | Full apply-to-status flow works; ownership tested |
| 7 | Employer dashboard + applicant review | Employer sees only own applicants |
| 8 | CV builder, preview, ReportLab PDF | PDF downloads with correct data |
| 9 | Interview prep, quizzes, scoring, history | Score calculation tested |
| 10 | Courses + progress tracking | Enrollment and completion work |
| 11 | Admin dashboard, CRUD, reports, Chart.js | All CRUD works; stats match DB |
| 12 | STRETCH: API import, caching, optional LLM explanations, email | Fallbacks verified by simulating API failure |
| 13 | Full test suite, security tests, test report (table: ID, module, steps, input, expected, actual [blank], status) | Coverage report produced |
| 14 | Documentation, diagrams, presentation, demo guide, viva Q&A | Docs consistent with code |

## Phase 0 checklist

1. Summarise the requirements; flag ambiguities and risks.
2. Confirm architecture and folder structure.
3. Dependency and tool checklist for Windows 11 (Python, Git, VS Code extensions, venv); check installed versions by running version commands.
4. SDLC model choice with justification and the full phase-by-phase plan.
5. Design system and page list per role.
6. Initial `PROJECT_STATE.md`.
