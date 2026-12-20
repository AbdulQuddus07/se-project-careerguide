from app.constants import ROLE_EMPLOYER
from app.extensions import db
from app.models import Course
from app.services import ai_chat


def test_ai_chat_requires_student(client, make_user, login):
    unauth = client.post("/api/chat", json={"message": "Hello"})
    assert unauth.status_code in (302, 401)

    make_user(email="emp_chat@example.com", role=ROLE_EMPLOYER)
    login("emp_chat@example.com")
    emp_resp = client.post("/api/chat", json={"message": "Hello"})
    assert emp_resp.status_code == 403


def test_ai_chat_dynamic_history_and_fallback(client, make_user, login, app, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    make_user(email="chat_student@example.com")
    with app.app_context():
        db.session.add(
            Course(
                title="Data Structures in Python",
                provider="Coursera",
                url="https://example.com/ds",
                description="Learn Python data structures.",
                category="Software Engineering",
                is_active=True,
            )
        )
        db.session.commit()

    login("chat_student@example.com")

    dash = client.get("/student/dashboard")
    assert dash.status_code == 200
    assert b"cg-ai-widget" in dash.data
    assert b"cg-ai-clear" in dash.data

    empty_resp = client.post("/api/chat", json={"message": "   "})
    assert empty_resp.status_code == 400

    # Test dynamic AI provider with multi-turn history
    captured = {}

    def fake_openai(url, model, prompt, history, system_prompt, api_key=None):
        captured["history"] = history
        captured["prompt"] = prompt
        return "Dynamic AI answer about recursion."

    monkeypatch.setattr(ai_chat, "_call_openai_compatible", fake_openai)
    dyn_resp = client.post(
        "/api/chat",
        json={
            "message": "Can you give an example?",
            "history": [
                {"role": "user", "content": "What is recursion?"},
                {"role": "assistant", "content": "Recursion is a function calling itself."},
            ],
        },
    )
    assert dyn_resp.status_code == 200
    dyn_data = dyn_resp.get_json()
    assert dyn_data["provider"] == "pollinations-ai"
    assert "Dynamic AI answer" in dyn_data["reply"]
    assert len(captured["history"]) == 2

    # Test offline fallback when external AI providers fail
    def fail_openai(*args, **kwargs):
        raise TimeoutError("offline")

    monkeypatch.setattr(ai_chat, "_call_openai_compatible", fail_openai)
    fb_resp = client.post("/api/chat", json={"message": "Recommend Python courses"})
    assert fb_resp.status_code == 200
    fb_data = fb_resp.get_json()
    assert fb_data["provider"] == "local-fallback"
    assert "Data Structures in Python" in fb_data["reply"]

    # Test AI CV summary generation
    cv_resp = client.post("/student/cv/ai-summary", follow_redirects=True)
    assert cv_resp.status_code == 200
    assert b"AI generated a tailored summary from your profile." in cv_resp.data
