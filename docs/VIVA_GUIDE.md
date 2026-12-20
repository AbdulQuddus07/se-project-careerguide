# CareerGuide: Viva & Demo Guide

## 1. Project Overview
CareerGuide is a full-stack Flask web application designed for university students, employers, and administrators:
- **Students**: Build profiles, upload photos, get rule-based career recommendations, browse & apply to jobs/internships, build & download ReportLab PDF CVs, practice technical/HR interview quizzes, track course progress, and use the **CareerGuide AI Assistant** floating chat widget.
- **Employers**: Register (pending admin verification), post/edit/toggle jobs & internships, review applicants, download applicant CVs, and update application statuses with automated student notifications.
- **Admins**: View platform analytics (Chart.js), verify/manage employers, manage courses, tune recommendation engine weights, and export CSV reports.

## 2. Demo Walkthrough
1. **Landing & Auth**: Open `/` -> log in as `student1@careerguide.local` / `Student@123` (or register a new student).
2. **Career Matches & AI Assistant**: Visit `/student/careers`, then click the floating **💬** chat bubble in the bottom-right corner to ask degree/course questions.
3. **Interview Prep & Courses**: Visit `/student/interview` to take a 5-question quiz and view score history; visit `/student/courses` to enroll and update progress.
4. **CV Builder & Apply**: Visit `/student/cv/` to preview/download a PDF CV, then apply to a job with the built CV.
5. **Employer & Admin**: Log in as `tech@careerguide.local` / `Employer@123` to review applicants, or `admin@careerguide.local` / `Admin@123` to view `/admin/dashboard`, verify employers, and export CSV reports.

## 3. Common Viva Q&A
- **Q: How does the recommendation engine work?**
  A: It computes a weighted score across skill match, proficiency, interests, degree relevance, and soft skills (`app/services/recommendation.py`), with weights configurable by admins in `/admin/engine-weights`.
- **Q: How does the AI chat widget work without paid APIs?**
  A: `app/services/ai_chat.py` tries free-tier providers (Google Gemini, Groq, OpenRouter) when API keys are set in `.env`, caches responses in `api_cache`, and falls back to a local database search over `courses` and `career_paths` if no key is configured or an API fails.
- **Q: How are uploads and routes secured?**
  A: Role-based access control (`@role_required`), CSRF protection on all forms and JSON chat requests, Pillow re-encoding for profile photos, magic-byte/zip-bomb checks for CVs, and files stored outside `static/`.
