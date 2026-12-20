"""Interview preparation and quiz scoring services."""

import json
import random

from app.extensions import db
from app.models import CareerCategory, InterviewQuestion, QuizResult


def parse_question(question: InterviewQuestion) -> dict:
    """Parse an InterviewQuestion's answer field into structured MCQ data."""
    options: list[str] = []
    correct = 0
    explanation = ""
    raw = (question.answer or "").strip()
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
            options = list(data.get("options") or [])
            correct = int(data.get("correct", 0))
            explanation = str(data.get("explanation") or "")
        except (ValueError, TypeError):
            explanation = raw
    else:
        explanation = raw

    return {
        "id": question.id,
        "career_category_id": question.career_category_id,
        "question": question.question,
        "difficulty": question.difficulty,
        "options": options,
        "correct": correct,
        "explanation": explanation,
    }


def list_categories() -> list[CareerCategory]:
    """Return career categories that have at least one active interview question."""
    return list(
        db.session.execute(
            db.select(CareerCategory)
            .join(InterviewQuestion, InterviewQuestion.career_category_id == CareerCategory.id)
            .where(InterviewQuestion.is_active.is_(True))
            .distinct()
            .order_by(CareerCategory.name.asc())
        ).scalars()
    )


def select_questions(
    category_id: int | None = None,
    difficulty: str | None = None,
    limit: int = 10,
    shuffle: bool = True,
) -> list[dict]:
    """Return active interview questions filtered by category and difficulty."""
    stmt = db.select(InterviewQuestion).where(InterviewQuestion.is_active.is_(True))
    if category_id:
        stmt = stmt.where(InterviewQuestion.career_category_id == category_id)
    if difficulty and difficulty in {"easy", "medium", "hard"}:
        stmt = stmt.where(InterviewQuestion.difficulty == difficulty)

    rows = list(db.session.execute(stmt.order_by(InterviewQuestion.id.asc())).scalars())
    if shuffle:
        random.shuffle(rows)
    if limit > 0:
        rows = rows[:limit]
    return [parse_question(q) for q in rows]


def score_quiz(questions: list[dict], submitted_answers: dict[int, int | None]) -> dict:
    """Score submitted MCQ answers against parsed questions.

    Returns a dict with score (0-100 float), correct_count, total_questions, and items.
    """
    total = len(questions)
    correct_count = 0
    items = []

    for q in questions:
        qid = q["id"]
        selected = submitted_answers.get(qid)
        correct_idx = q["correct"]
        is_correct = selected is not None and selected == correct_idx
        if is_correct:
            correct_count += 1
        items.append(
            {
                "id": qid,
                "question": q["question"],
                "difficulty": q["difficulty"],
                "options": q["options"],
                "selected": selected,
                "correct": correct_idx,
                "is_correct": is_correct,
                "explanation": q["explanation"],
            }
        )

    score = round((correct_count / total) * 100, 1) if total > 0 else 0.0
    return {
        "score": score,
        "correct_count": correct_count,
        "total_questions": total,
        "items": items,
    }


def save_quiz_result(
    profile_id: int,
    category_id: int | None,
    score: float,
    total_questions: int,
) -> QuizResult:
    """Persist a completed quiz result."""
    result = QuizResult(
        student_profile_id=profile_id,
        career_category_id=category_id or None,
        score=score,
        total_questions=total_questions,
    )
    db.session.add(result)
    db.session.commit()
    return result


def quiz_history(profile_id: int, limit: int = 20) -> list[tuple[QuizResult, str]]:
    """Return recent quiz results for a student paired with category name."""
    rows = db.session.execute(
        db.select(QuizResult, CareerCategory.name)
        .outerjoin(CareerCategory, QuizResult.career_category_id == CareerCategory.id)
        .where(QuizResult.student_profile_id == profile_id)
        .order_by(QuizResult.created_at.desc(), QuizResult.id.desc())
        .limit(limit)
    ).all()
    return [(row[0], row[1] or "All Categories") for row in rows]
