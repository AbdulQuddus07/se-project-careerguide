# CareerGuide

AI-assisted career guidance and job finder system (Flask). Software Engineering semester project.

Development follows `.github/copilot-instructions.md`, `docs/SPEC.md` and `docs/ROADMAP.md`.
The complete current Windows setup is below.

## Windows 11 setup

Run these commands from the project root in PowerShell:

```powershell
py -3.12 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Generate a random secret with the command below and replace SECRET_KEY in .env.
venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
$env:FLASK_APP = "run.py"
venv\Scripts\python.exe -m flask db upgrade
venv\Scripts\python.exe seed.py
venv\Scripts\python.exe run.py
```

The application loads its secret and optional service settings from `.env`. Keep `.env`
local and never commit it.

Open `http://127.0.0.1:5000/`.

If you already had the project set up before a new phase, apply new database changes with:

```powershell
$env:FLASK_APP = "run.py"
venv\Scripts\python.exe -m flask db upgrade
```

Run tests with:

```powershell
venv\Scripts\python.exe -m pytest -v
```

## Sample demo accounts (local demonstration only)

These are seeded sample accounts for local demonstrations. Do not use these credentials
for real accounts or deploy them to a public environment.

| Role | Email | Demo password |
|---|---|---|
| Admin | `admin@careerguide.local` | `Admin@123` |
| Employer | `tech@careerguide.local` | `Employer@123` |
| Employer | `business@careerguide.local` | `Employer@123` |
| Student | `student1@careerguide.local` | `Student@123` |
| Student | `student2@careerguide.local` | `Student@123` |
| Student | `student3@careerguide.local` | `Student@123` |

Seeded careers, skills, courses, job listings, profiles and salaries are sample data.
Courses link to external providers; course content is not hosted by CareerGuide.
You can log in with these accounts at `/auth/login`. Student and employer sign-up are at
`/auth/register/student` and `/auth/register/employer` (new employers wait for administrator
verification). While no email server is configured, a password-reset link is shown on screen
(development mode, setting `DEV_SHOW_RESET_LINK`).

Create a real administrator with:

```powershell
$env:FLASK_APP = "run.py"
venv\Scripts\python.exe -m flask create-admin
```

## Showing the project (5 to 7 minute walkthrough)

1. **Landing page** (`/`): hero, features, how it works. Point out the "rule-based, not machine learning" note.
2. **Student** (`student1@careerguide.local`): open **My profile**, fill in phone, interests, add an education entry and a photo.
   Open **Skills** and add Python, SQL, Excel and Communication. Watch **Profile completion** rise on the dashboard.
3. **Career matches**: show the ranked careers, then open one to show the score breakdown, missing skills and free courses.
4. **CV builder**: open **CV builder**, write an objective, import education from the profile, add an experience, a project and a
   certificate, then **Preview** and **Download PDF**.
   **Jobs**: open **Jobs**, search "developer", filter by city and experience, open a job and **apply**, ticking
   *Use my CV from the CV builder* (or uploading a PDF).
   Open **My applications** to show the status, and **Internships** for the second tab.
5. **Employer** (`tech@careerguide.local`): open the dashboard (applications awaiting review) and **Notifications**.
   Open **Applicants**, review the student's profile, skills, education, cover note and download the CV, then
   **Shortlist**, **Invite to interview** and **Accept**. Post a new job, then close and reopen it.
   Switch back to the student to show the new status on **My applications** and the notifications.
6. **Admin** (`admin@careerguide.local`): open the dashboard counts and **Engine weights**; change a weight and show the student's ranking move.
7. **Security talking points**: password hashing, CSRF tokens, role checks (a student opening `/admin/dashboard` gets 403),
   CV files kept outside the public folder, and the test suite (`pytest`).

Phases 9 to 14 (interview quizzes, course tracking, admin management screens and reports, documentation)
are not built yet.

Known limitation: CV PDFs cannot print non-Latin scripts such as Urdu (they appear as `?`).
