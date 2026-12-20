from app.extensions import db
from app.models import InterviewQuestion, QuizResult
from app.services import interview as interview_service


def test_score_quiz_calculation():
    questions = [
        {"id": 1, "question": "Q1", "difficulty": "easy", "options": ["A", "B"], "correct": 1, "explanation": "B"},
        {"id": 2, "question": "Q2", "difficulty": "medium", "options": ["C", "D"], "correct": 0, "explanation": "C"},
    ]
    res = interview_service.score_quiz(questions, {1: 1, 2: 1})
    assert res["correct_count"] == 1
    assert res["total_questions"] == 2
    assert res["score"] == 50.0
    assert res["items"][0]["is_correct"] is True
    assert res["items"][1]["is_correct"] is False


def test_student_interview_flow(client, make_user, login, app):
    make_user(email="quiz_student@example.com")
    with app.app_context():
        q = InterviewQuestion(
            question="Sample test question?",
            answer='{"options": ["Opt A", "Opt B"], "correct": 0, "explanation": "Opt A is right"}',
            difficulty="easy",
            is_active=True,
        )
        db.session.add(q)
        db.session.commit()
        qid = q.id

    login("quiz_student@example.com")

    resp = client.get("/student/interview")
    assert resp.status_code == 200
    assert b"Interview Preparation" in resp.data

    quiz_resp = client.get("/student/interview/quiz?count=1")
    assert quiz_resp.status_code == 200

    submit_resp = client.post(
        "/student/interview/quiz",
        data={"question_ids": str(qid), f"answer_{qid}": "0"},
        follow_redirects=True,
    )
    assert submit_resp.status_code == 200
    assert b"100.0%" in submit_resp.data

    with app.app_context():
        assert db.session.query(QuizResult).count() >= 1
