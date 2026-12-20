"""AI Study & Career Assistant service with multi-turn conversation history and free AI providers."""

import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from app.extensions import db
from app.models import CareerPath, Course, CourseEnrollment, Skill, StudentProfile, StudentSkill

_RESPONSE_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SECONDS = 600


def _build_system_prompt(profile: StudentProfile | None) -> str:
    degree = profile.degree if profile and profile.degree else "University Student"
    uni = profile.university if profile and profile.university else "their university"
    interests = profile.interests if profile and profile.interests else "general academics"

    skills_list: list[str] = []
    enrolled_list: list[str] = []
    if profile:
        skill_rows = db.session.execute(
            db.select(Skill.name)
            .join(StudentSkill, StudentSkill.skill_id == Skill.id)
            .where(StudentSkill.student_profile_id == profile.id)
        ).scalars()
        skills_list = list(skill_rows)[:12]

        course_rows = db.session.execute(
            db.select(Course.title)
            .join(CourseEnrollment, CourseEnrollment.course_id == Course.id)
            .where(CourseEnrollment.student_profile_id == profile.id)
        ).scalars()
        enrolled_list = list(course_rows)[:8]

    skills_str = ", ".join(skills_list) if skills_list else "not yet listed"
    courses_str = ", ".join(enrolled_list) if enrolled_list else "none yet"

    return (
        "You are CareerGuide AI, an intelligent, friendly academic and career assistant for "
        f"a student studying {degree} at {uni}. "
        f"Their interests: {interests}. "
        f"Their listed skills: {skills_str}. "
        f"Their enrolled courses: {courses_str}. "
        "Answer their academic questions, explain degree concepts clearly, suggest study resources, "
        "and help with course or career planning. Maintain natural conversational context."
    )


def _normalize_history(history: list[dict] | None) -> list[dict]:
    """Keep up to the last 10 valid user/assistant turns."""
    cleaned = []
    for item in (history or [])[-10:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            cleaned.append({"role": role, "content": content[:1000]})
    return cleaned


def _call_gemini(prompt: str, history: list[dict], system_prompt: str, api_key: str) -> str | None:
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-flash-latest:generateContent?key={api_key}"
    )
    contents = []
    for turn in history:
        gemini_role = "model" if turn["role"] == "assistant" else "user"
        contents.append({"role": gemini_role, "parts": [{"text": turn["content"]}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 600},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    candidates = data.get("candidates") or []
    if not candidates:
        return None
    parts = candidates[0].get("content", {}).get("parts") or []
    return parts[0].get("text") if parts else None


def _call_openai_compatible(
    url: str,
    model: str,
    prompt: str,
    history: list[dict],
    system_prompt: str,
    api_key: str | None = None,
) -> str | None:
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": 600,
        "temperature": 0.6,
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices:
        return None
    return choices[0].get("message", {}).get("content")


def _local_fallback(profile: StudentProfile | None, message: str) -> dict:
    """Offline fallback searching local courses and career paths."""
    q_lower = message.lower()
    words = [w.strip(".,?!;:") for w in q_lower.split() if len(w.strip(".,?!;:")) >= 3]

    matched_courses = []
    for course in db.session.execute(
        db.select(Course).where(Course.is_active.is_(True))
    ).scalars():
        text = f"{course.title} {course.category or ''} {course.description or ''}".lower()
        if any(w in text for w in words):
            matched_courses.append(
                {"title": course.title, "provider": course.provider, "url": course.url}
            )
        if len(matched_courses) >= 3:
            break

    matched_careers = []
    for career in db.session.execute(db.select(CareerPath)).scalars():
        text = f"{career.title} {career.description or ''}".lower()
        if any(w in text for w in words):
            matched_careers.append(career.title)
        if len(matched_careers) >= 2:
            break

    degree = profile.degree if profile and profile.degree else "your degree"
    lines = [f"Offline mode — here is what I found for **{degree}**:"]
    if matched_courses:
        lines.append("\n**Recommended Courses:**")
        for c in matched_courses:
            lines.append(f"- {c['title']} ({c['provider']}) — {c['url']}")
    if matched_careers:
        lines.append(f"\n**Related Career Paths:** {', '.join(matched_careers)}")
    if not matched_courses and not matched_careers:
        lines.append(
            "Explore **Courses & Progress**, **Interview Prep**, or **Career Matches** for more resources."
        )
    return {
        "reply": "\n".join(lines),
        "provider": "local-fallback",
        "sources": matched_courses,
    }


def ask_assistant(
    profile: StudentProfile | None,
    message: str,
    history: list[dict] | None = None,
) -> dict:
    """Query free-tier AI providers with conversation history, falling back to local DB."""
    clean_msg = (message or "").strip()
    if not clean_msg:
        return {"reply": "Please enter a question.", "provider": "none", "sources": []}

    clean_history = _normalize_history(history)
    cache_key = None
    if not clean_history:
        raw_key = f"{profile.id if profile else 0}:{clean_msg.lower()}"
        cache_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:24]
        cached = _RESPONSE_CACHE.get(cache_key)
        if cached and (time.time() - cached[0]) < _CACHE_TTL_SECONDS:
            return cached[1]

    system_prompt = _build_system_prompt(profile)
    reply_text = None
    provider_used = "local-fallback"

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    openrouter_key = os.environ.get("OPENROUTER_API_KEY", "").strip()

    if gemini_key:
        try:
            reply_text = _call_gemini(clean_msg, clean_history, system_prompt, gemini_key)
            if reply_text:
                provider_used = "google-gemini"
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            reply_text = None

    if not reply_text and groq_key:
        try:
            reply_text = _call_openai_compatible(
                "https://api.groq.com/openai/v1/chat/completions",
                "llama-3.1-8b-instant",
                clean_msg,
                clean_history,
                system_prompt,
                groq_key,
            )
            if reply_text:
                provider_used = "groq"
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            reply_text = None

    if not reply_text and openrouter_key:
        try:
            reply_text = _call_openai_compatible(
                "https://openrouter.ai/api/v1/chat/completions",
                "meta-llama/llama-3.2-3b-instruct:free",
                clean_msg,
                clean_history,
                system_prompt,
                openrouter_key,
            )
            if reply_text:
                provider_used = "openrouter"
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            reply_text = None

    # Free, no-key-required AI fallback (Pollinations OpenAI-compatible endpoint)
    if not reply_text:
        try:
            reply_text = _call_openai_compatible(
                "https://text.pollinations.ai/openai",
                "openai",
                clean_msg,
                clean_history,
                system_prompt,
                api_key=None,
            )
            if reply_text:
                provider_used = "pollinations-ai"
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            reply_text = None

    if reply_text:
        result = {"reply": reply_text, "provider": provider_used, "sources": []}
        if cache_key:
            _RESPONSE_CACHE[cache_key] = (time.time(), result)
        return result
    return _local_fallback(profile, clean_msg)


def generate_cv_summary(profile: StudentProfile | None, student_name: str = "Student") -> str:
    """Generate a tailored 2-3 sentence CV summary/objective from the student's profile."""
    degree = profile.degree if profile and profile.degree else "University Student"
    uni = profile.university if profile and profile.university else ""
    interests = profile.interests if profile and profile.interests else ""
    experience = profile.experience if profile and profile.experience else ""

    prompt = (
        f"Write a concise, professional 2-3 sentence CV summary/objective in first person "
        f"(without using 'I' excessively) for {student_name}, a {degree} student"
        + (f" at {uni}" if uni else "")
        + (f" interested in {interests}" if interests else "")
        + (f". Experience notes: {experience}" if experience else "")
        + ". Return ONLY the summary paragraph, no quotes or headings."
    )
    res = ask_assistant(profile, prompt)
    if res.get("provider") != "local-fallback" and res.get("reply"):
        return res["reply"].strip()

    # Clean local fallback if offline
    uni_part = f" at {uni}" if uni else ""
    int_part = f" with a strong interest in {interests}" if interests else ""
    return (
        f"Motivated {degree} student{uni_part}{int_part}, "
        "seeking opportunities to apply academic knowledge and technical skills in a practical, growth-oriented environment."
    )


def generate_ai_interview_questions(
    profile: StudentProfile | None,
    topic: str = "Software Engineering",
    difficulty: str = "medium",
    count: int = 5,
) -> list[dict]:
    """Generate structured MCQ interview questions using AI, with empty list fallback."""
    clean_topic = (topic or "Software Engineering").strip()[:100]
    clean_diff = difficulty if difficulty in {"easy", "medium", "hard"} else "medium"
    n = max(1, min(10, int(count)))

    prompt = (
        f"Generate {n} multiple-choice interview questions on '{clean_topic}' at '{clean_diff}' difficulty. "
        "Return ONLY a valid JSON array of objects, each with keys: "
        '"question" (string), "options" (array of 4 strings), "correct" (integer 0-3), "explanation" (string). '
        "No markdown fences, no extra text."
    )
    res = ask_assistant(profile, prompt)
    raw = (res.get("reply") or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`").lstrip("json").strip()
    try:
        items = json.loads(raw)
        if not isinstance(items, list):
            return []
        parsed = []
        for idx, item in enumerate(items[:n], start=1):
            opts = item.get("options") or []
            if len(opts) >= 2 and item.get("question"):
                parsed.append(
                    {
                        "id": 100000 + idx,
                        "question": str(item["question"]),
                        "difficulty": clean_diff,
                        "options": [str(o) for o in opts[:4]],
                        "correct": int(item.get("correct", 0)),
                        "explanation": str(item.get("explanation") or ""),
                    }
                )
        return parsed
    except (ValueError, TypeError, KeyError):
        return []
