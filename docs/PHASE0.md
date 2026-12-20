# Phase 0: Requirements and Design Baseline

## 1. Requirements summary

CareerGuide is a Flask web application for Pakistani students and job seekers. It helps users
discover suitable careers, identify skill gaps, find jobs and internships, build CVs,
practise interviews, complete courses and receive notifications.

### MVP

- Authentication and role separation for students, employers and admins.
- Student profiles, education, skills and profile-completion percentage.
- A transparent rule-based career recommendation engine.
- Job and internship browsing, filtering, applications and application-status tracking.
- Employer posting, applicant review and access restricted to owned jobs.
- A basic admin dashboard and management features.

### Core

- CV builder and ReportLab PDF export.
- Interview preparation, quizzes, scoring and history.
- Courses and course-progress tracking.
- Internships and notifications.
- Chart.js analytics.

### Stretch

- External job API import with caching.
- Optional LLM rephrasing of rule-based explanations.
- Email sending.
- CSV export, skill-gap radar chart, dark mode and REST JSON API.

## 2. Requirements analysis

### Functional decisions

- Roles are `student`, `employer` and `admin`.
- Student and employer registration are public; admin accounts are created through a CLI command.
- Employers require admin verification before posting jobs.
- Job, salary, university and course seed records are visibly labelled as sample data.
- Recommendations use the weighted rule-based formula from `docs/SPEC.md`, not machine learning.
- SQLite is the default database. SQLAlchemy models must remain compatible with optional MySQL.
- Password reset links may be shown in development mode when SMTP is not configured.

### Ambiguities and assumptions

| Topic | Current assumption | Resolution |
|---|---|---|
| Employer verification | New employers remain unverified until an admin verifies them | Confirm during employer workflow testing |
| Resume storage | Files stay outside `static/` and use authorized downloads | Accepted extensions, MIME checks and size limits must be implemented |
| Course content | The app stores metadata and external links, not hosted lessons | Confirmed by the specification |
| External job API | Stretch only; local seeded jobs remain the fallback | Verify terms and limits before Phase 12 |
| Email delivery | Stretch; development reset links are shown locally | Add SMTP only after core phases pass |
| Recommendations | Curated career-path seed data maps to profile fields | Final mappings belong to seed-data review |

### Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---:|---:|---|
| Dependency incompatibility | Medium | Medium | Use Python 3.12 and a tested virtual environment |
| External APIs change or fail | Medium | Low | Use local fallback data, timeout and cache |
| Recommendation rules produce disputed results | Medium | Medium | Show matched/missing skills and hand-calculated tests |
| Upload abuse or private-file exposure | Medium | High | Validate extension and MIME, limit size, randomize names and authorize downloads |
| Missing role or ownership checks | Medium | High | Central role guard and route/IDOR tests |
| Scope exceeds available work time | Medium | High | Finish each phase before starting the next |
| Sample data mistaken for real statistics | Low | Medium | Label every salary and seeded record as sample data |

## 3. Architecture and folder structure

Use the Flask app-factory pattern:

- `create_app()` loads configuration and initializes extensions.
- Blueprints separate public, auth, student, employer and admin routes.
- Route functions remain thin; business logic lives in `app/services/`.
- SQLAlchemy models contain persistence definitions.
- Flask-WTF forms handle validation and CSRF.
- Jinja templates render through layouts and reusable components.
- Protected routes use `@role_required` and explicit ownership checks.
- Uploaded files remain outside `static/` and require authorized routes.

```text
careerguide/
├── .github/
├── PROJECT_STATE.md
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── run.py
├── seed.py
├── migrations/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── extensions.py
│   ├── constants.py
│   ├── models/
│   ├── forms/
│   ├── services/
│   ├── routes/
│   ├── utils/
│   ├── templates/
│   └── static/
├── uploads/
├── instance/
├── logs/
├── data/
├── tests/
└── docs/
```

## 4. Dependency and tool checklist for Windows 11

| Tool/dependency | Required status |
|---|---|
| Python 3.12 | Required runtime |
| pip | Install and update packages inside `venv` |
| Git | Required for source control |
| VS Code | Required editor |
| Python and Pylance extensions | Required for interpreter and diagnostics |
| `venv` | Create locally in Phase 1 |
| Flask, Flask-SQLAlchemy, Flask-Migrate | Phase 1 |
| Flask-Login, Flask-WTF, Flask-Limiter | Authentication phase |
| PyMySQL | Optional, only for MySQL configuration |
| Bootstrap 5, Font Awesome, Chart.js | UI and analytics |
| ReportLab | CV PDF generation |
| `requests` | Optional external API integration |
| python-dotenv | Environment configuration |
| pytest, pytest-flask, coverage | Testing phases |
| ruff, black | Linting and formatting |

Set up Python 3.12:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

## 5. SDLC choice

Use an incremental and iterative SDLC with the roadmap as a sequence of acceptance-gated
phases. This lets each foundation phase be demonstrated before dependent features are built.
The MVP is completed before CORE, and stretch work is completed only after core acceptance.

## 6. Development sequence

Development follows every roadmap phase in order, from Phase 0 through Phase 14:

| Phase | Scope |
|---|---|
| 0 | Requirements, risks, architecture, dependencies, SDLC, design system and baseline |
| 1 | Skeleton, app factory, configuration, extensions, models, migrations and seed data |
| 2 | Base layouts, components, landing page, error pages and route guards |
| 3 | Authentication, password reset and admin creation |
| 4 | Student profile, education, skills, uploads and profile completion |
| 5 | Recommendation engine, results UI and admin weight tuning |
| 6 | Jobs, internships, applications, status tracking and notifications |
| 7 | Employer dashboard and applicant review |
| 8 | CV builder, preview and PDF export |
| 9 | Interview quizzes, scoring and history |
| 10 | Courses and progress tracking |
| 11 | Admin dashboard, CRUD, reports and analytics |
| 12 | Stretch integrations: API import, cache, optional LLM and email |
| 13 | Full test suite, security tests and test report |
| 14 | Final documentation, diagrams, presentation and viva Q&A |

The critical path is: authentication -> profile -> recommendation/jobs -> employer review ->
admin -> test/security pass -> documentation. One phase is completed and approved before
the next phase starts.

## 7. Design system

### Brand

- Primary blue: `#2563EB`
- Secondary blue: `#1E40AF`
- Light surface: `#F8FAFC`
- Text: `#0F172A`
- Muted text: `#64748B`
- Success: `#198754`
- Warning: `#FFC107`
- Danger: `#DC3545`
- White: `#FFFFFF`

### Typography

- Font: Inter or Poppins with system fallback.
- Page title: 32-40 px desktop, 28 px mobile.
- Section title: 24 px.
- Card title: 18-20 px.
- Body: 16 px.
- Caption: 14 px.
- Line height: 1.5.

### Spacing

Use Bootstrap's spacing scale and a four-pixel rhythm: 4, 8, 12, 16, 24, 32, 48 px.

### Components

- Collapsible role sidebar and responsive navbar.
- Primary, secondary, outline and danger buttons.
- Stat cards.
- Searchable, sortable and paginated tables.
- Confirm-delete modals.
- Toasts and inline validation.
- Empty states and loading spinners.
- Reusable cards, badges, alerts, pagination and page headers.

### Accessibility

- WCAG-oriented text contrast.
- Visible keyboard focus.
- Labels associated with form controls.
- Semantic headings and landmarks.
- Mobile-first Bootstrap layout.
- Accessible chart text summaries where possible.

## 8. Page list and text wireframes

### Public

```text
[Navbar: CareerGuide | Login | Register]
[Hero: title | description | Get Started | Browse Jobs]
[Feature cards]
[How It Works: 1 Profile 2 Recommendations 3 Apply]
[Footer]
```

Other public pages: login, student/employer registration, forgot password and reset password.

### Student

- Dashboard.
- Profile and skills.
- Career recommendations.
- Job and internship browsing and detail.
- Application history.
- CV builder and PDF preview.
- Interview quizzes and history.
- Courses and progress.
- Notifications.

### Employer

- Dashboard.
- Company profile.
- Job and internship management.
- Applicant list and applicant detail.
- Application status changes.
- Basic analytics.

### Admin

- Dashboard with counts and Chart.js charts.
- Student, employer, job and internship management.
- Career category, career path, skill and engine-weight management.
- Course and interview-question management.
- Reports and analytics.
- Error pages: 403, 404 and 500.

## 9. Phase 0 acceptance

No application code has been created. Phase 0 is complete when the user approves the full
requirements baseline, architecture and design system. Implementation begins with Phase 1
only after "Continue" is given.
