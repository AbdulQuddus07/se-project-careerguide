"""Rule-based career recommendation engine.

This is a transparent weighted-scoring algorithm, NOT a machine-learning model. For each career:

    score = w_skill    * technical_skill_match
          + w_interest * interest_match
          + w_degree   * degree_relevance
          + w_soft     * soft_skill_match
          + w_pref     * preferred_field_match            (every component is between 0 and 1)

* technical/soft skill match: for each skill the career requires, the student earns
  min(own level / required level, 1) of that skill's weight; the result is divided by the total weight.
* interest match: share of the student's interests (at most 3 are counted) found in the career's
  title, category, description or required skill names.
* degree relevance: 1.0 for a "strong" degree keyword of the career's category, 0.5 for a "related"
  one, otherwise 0 (see recommendation_rules.py).
* preferred field match: 1 if the student's preferred field is the career's category, otherwise 0.

The weights live in the `engine_weights` table (an administrator can tune them). The functions that
calculate scores are pure (no Flask, no database) so each number can be reproduced by hand.
"""

import re
from dataclasses import dataclass, field

from app.constants import SKILL_SOFT, SKILL_TECHNICAL
from app.extensions import db
from app.models import (
    CareerPath,
    CareerPathSkill,
    CareerRecommendation,
    Course,
    EngineWeight,
    Skill,
    StudentSkill,
)
from app.services.recommendation_rules import (
    CAREER_CATEGORY_COURSES,
    DEGREE_RULES,
    SKILL_COURSE_CATEGORY,
)
from app.utils.time import utc_now

DEFAULT_WEIGHTS = {
    "skill_match": 0.50,
    "interest_match": 0.20,
    "degree_relevance": 0.15,
    "soft_skill_match": 0.10,
    "preferred_field_match": 0.05,
}
COMPONENT_LABELS = {
    "skill_match": "Technical skills",
    "interest_match": "Interests",
    "degree_relevance": "Degree",
    "soft_skill_match": "Soft skills",
    "preferred_field_match": "Preferred field",
}
MAX_INTERESTS_COUNTED = 3
MAX_COURSES_PER_CAREER = 3
_STOP_WORDS = {"and", "the", "for", "with", "etc"}


# --------------------------------------------------------------------------------------
# Plain data containers
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Requirement:
    skill_id: int
    name: str
    kind: str  # "technical" or "soft"
    weight: float
    required_level: int


@dataclass(frozen=True)
class CareerData:
    id: int
    title: str
    category: str
    description: str
    requirements: tuple[Requirement, ...]
    salary_min: int | None = None
    salary_max: int | None = None


@dataclass(frozen=True)
class StudentData:
    skills: dict[int, int]  # skill_id -> proficiency 1-5
    interests: tuple[str, ...] = ()
    degree_text: str = ""
    preferred_field: str = ""


@dataclass
class SkillStatus:
    name: str
    kind: str
    required_level: int
    student_level: int  # 0 when the student does not have the skill
    weight: float


@dataclass
class CareerResult:
    career: CareerData
    percent: float
    components: dict  # name -> {"score", "weight", "points"}
    meets: list = field(default_factory=list)  # SkillStatus the student already meets
    improve: list = field(
        default_factory=list
    )  # has the skill, but below the required level
    missing: list = field(default_factory=list)  # does not have the skill
    matched_interests: list = field(default_factory=list)
    degree_strength: str = "none"  # strong | related | none
    explanation: str = ""
    courses: list = field(default_factory=list)


# --------------------------------------------------------------------------------------
# Pure scoring functions
# --------------------------------------------------------------------------------------
def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9+#]+", (text or "").lower())


def _word_matches(a: str, b: str) -> bool:
    if a == b:
        return True
    return len(a) >= 3 and len(b) >= 3 and (a.startswith(b) or b.startswith(a))


def career_keyword_text(career: CareerData) -> str:
    description = re.sub(r"^Sample data:\s*", "", career.description or "")
    skill_names = " ".join(r.name for r in career.requirements)
    return f"{career.title} {career.category} {description} {skill_names}"


def match_interests(interests, career: CareerData) -> list[str]:
    """Return the student's interests that appear in the career's keyword text."""
    text = career_keyword_text(career).lower()
    career_words = _words(text)
    matched = []
    for interest in interests:
        phrase = " ".join(_words(interest))
        if not phrase:
            continue
        tokens = [t for t in phrase.split() if len(t) >= 3 and t not in _STOP_WORDS]
        phrase_found = phrase in " ".join(career_words)
        tokens_found = bool(tokens) and all(
            any(_word_matches(t, w) for w in career_words) for t in tokens
        )
        if phrase_found or tokens_found:
            matched.append(interest)
    return matched


def degree_relevance(degree_text: str, category: str) -> tuple[float, str]:
    rules = DEGREE_RULES.get(category)
    text = " ".join(_words(degree_text))
    if not rules or not text:
        return 0.0, "none"

    def found(keywords):
        return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keywords)

    if found(rules["strong"]):
        return 1.0, "strong"
    if found(rules["related"]):
        return 0.5, "related"
    return 0.0, "none"


def _group_score(statuses: list[SkillStatus]) -> float:
    total = sum(s.weight for s in statuses)
    if total == 0:
        return 0.0
    earned = sum(
        s.weight * min(s.student_level / s.required_level, 1.0) for s in statuses
    )
    return earned / total


def normalise_weights(raw: dict | None) -> dict:
    """Use the stored weights, fall back to defaults, and rescale so they add up to 1."""
    weights = {
        name: float((raw or {}).get(name, default))
        for name, default in DEFAULT_WEIGHTS.items()
    }
    total = sum(weights.values())
    if total <= 0:
        weights, total = dict(DEFAULT_WEIGHTS), sum(DEFAULT_WEIGHTS.values())
    return {name: value / total for name, value in weights.items()}


def score_career(
    student: StudentData, career: CareerData, weights: dict
) -> CareerResult:
    weights = normalise_weights(weights)
    statuses = []
    for req in career.requirements:
        level = student.skills.get(req.skill_id, 0)
        statuses.append(
            SkillStatus(req.name, req.kind, req.required_level, level, req.weight)
        )
    technical = [s for s in statuses if s.kind == SKILL_TECHNICAL]
    soft = [s for s in statuses if s.kind == SKILL_SOFT]

    interests = list(student.interests)
    matched_interests = match_interests(interests, career)
    counted = min(len(interests), MAX_INTERESTS_COUNTED)
    interest_score = min(1.0, len(matched_interests) / counted) if counted else 0.0
    degree_score, degree_strength = degree_relevance(
        student.degree_text, career.category
    )
    preferred = (
        1.0
        if student.preferred_field and student.preferred_field == career.category
        else 0.0
    )

    scores = {
        "skill_match": _group_score(technical),
        "interest_match": interest_score,
        "degree_relevance": degree_score,
        "soft_skill_match": _group_score(soft),
        "preferred_field_match": preferred,
    }
    components = {
        name: {
            "score": scores[name],
            "weight": weights[name],
            "points": scores[name] * weights[name] * 100,
        }
        for name in DEFAULT_WEIGHTS
    }
    percent = round(sum(c["points"] for c in components.values()), 1)

    result = CareerResult(
        career=career,
        percent=percent,
        components=components,
        meets=[s for s in statuses if s.student_level >= s.required_level],
        improve=[s for s in statuses if 0 < s.student_level < s.required_level],
        missing=[s for s in statuses if s.student_level == 0],
        matched_interests=matched_interests,
        degree_strength=degree_strength,
    )
    result.explanation = build_explanation(result, student, technical)
    return result


def rank_careers(student: StudentData, careers, weights: dict) -> list[CareerResult]:
    results = [score_career(student, career, weights) for career in careers]
    return sorted(results, key=lambda r: (-r.percent, r.career.title))


def build_explanation(
    result: CareerResult, student: StudentData, technical: list[SkillStatus]
) -> str:
    career = result.career
    tech_meets = sum(1 for s in technical if s.student_level >= s.required_level)
    tech_partial = sum(1 for s in technical if 0 < s.student_level < s.required_level)
    parts = [
        f"You meet {tech_meets} of the {len(technical)} technical skills this career looks for"
        + (
            f", and have {tech_partial} more at a lower level than needed."
            if tech_partial
            else "."
        )
    ]
    if result.matched_interests:
        parts.append(
            "Your interests ("
            + ", ".join(result.matched_interests)
            + ") match this career."
        )
    elif student.interests:
        parts.append("None of your listed interests match this career's keywords.")
    else:
        parts.append("Add interests to your profile to improve this part of the score.")
    if result.degree_strength == "strong":
        parts.append(f"Your degree is closely related to the {career.category} field.")
    elif result.degree_strength == "related":
        parts.append(f"Your degree is somewhat related to the {career.category} field.")
    elif student.degree_text:
        parts.append(
            "Your degree is not directly related to this field, which does not rule it out."
        )
    else:
        parts.append(
            "Add your degree to your profile to improve this part of the score."
        )
    if student.preferred_field == career.category:
        parts.append("It is in your preferred career field.")
    return " ".join(parts)


# --------------------------------------------------------------------------------------
# Courses
# --------------------------------------------------------------------------------------
def _title_mentions(title: str, skill_name: str) -> bool:
    """Whole-word match, so 'Java' does not match 'JavaScript'."""
    pattern = rf"(?<![A-Za-z0-9]){re.escape(skill_name)}(?![A-Za-z0-9])"
    return re.search(pattern, title or "", flags=re.IGNORECASE) is not None


def suggest_courses(
    result: CareerResult, courses: list, limit: int = MAX_COURSES_PER_CAREER
) -> list[dict]:
    """Pick free-course links for the most important skills the student still needs."""
    gaps = sorted(result.missing + result.improve, key=lambda s: (-s.weight, s.name))
    gaps = [g for g in gaps if g.kind == SKILL_TECHNICAL]
    picked, seen = [], set()

    def add(course, reason):
        if course.id not in seen and len(picked) < limit:
            seen.add(course.id)
            picked.append({"course": course, "reason": reason})

    for gap in gaps:
        wanted = {gap.name.lower(), SKILL_COURSE_CATEGORY.get(gap.name, "").lower()} - {
            ""
        }
        # A course qualifies by category OR because its title names the skill (e.g. "... Pandas").
        candidates = [
            c
            for c in courses
            if (c.category or "").lower() in wanted
            or _title_mentions(c.title, gap.name)
        ]
        candidates.sort(key=lambda c: (not _title_mentions(c.title, gap.name), c.title))
        for course in candidates:
            add(course, f"Helps with {gap.name}")
            break
    for category in CAREER_CATEGORY_COURSES.get(result.career.category, []):
        for course in sorted(
            (c for c in courses if c.category == category), key=lambda c: c.title
        ):
            add(course, f"Useful background for {result.career.category} careers")
    return picked


# --------------------------------------------------------------------------------------
# Database layer
# --------------------------------------------------------------------------------------
def load_weights() -> dict:
    return normalise_weights({w.name: w.weight for w in EngineWeight.query.all()})


def load_careers() -> list[CareerData]:
    careers = (
        CareerPath.query.filter_by(is_active=True).order_by(CareerPath.title).all()
    )
    links = (
        db.session.query(CareerPathSkill, Skill)
        .join(Skill, Skill.id == CareerPathSkill.skill_id)
        .filter(CareerPathSkill.career_path_id.in_([c.id for c in careers]))
        .all()
        if careers
        else []
    )
    by_career: dict[int, list[Requirement]] = {}
    for link, skill in links:
        by_career.setdefault(link.career_path_id, []).append(
            Requirement(
                skill.id,
                skill.name,
                skill.category,
                float(link.weight),
                int(link.required_level),
            )
        )
    from app.models import CareerCategory

    categories = {c.id: c.name for c in CareerCategory.query.all()}
    return [
        CareerData(
            id=c.id,
            title=c.title,
            category=categories.get(c.category_id, ""),
            description=c.description or "",
            requirements=tuple(
                sorted(by_career.get(c.id, []), key=lambda r: (-r.weight, r.name))
            ),
            salary_min=c.sample_salary_min,
            salary_max=c.sample_salary_max,
        )
        for c in careers
    ]


def load_student(profile) -> StudentData:
    from app.models import Education

    rows = StudentSkill.query.filter_by(student_profile_id=profile.id).all()
    education = Education.query.filter_by(student_profile_id=profile.id).all()
    degree_parts = [profile.degree or ""] + [
        f"{e.degree} {e.field_of_study or ''}" for e in education
    ]
    interests = tuple(
        i.strip() for i in (profile.interests or "").split(",") if i.strip()
    )
    return StudentData(
        skills={row.skill_id: row.proficiency for row in rows},
        interests=interests,
        degree_text=" ".join(part for part in degree_parts if part),
        preferred_field=profile.preferred_field or "",
    )


def recommend_for_profile(profile, persist: bool = False) -> list[CareerResult]:
    """Rank every active career for a student; optionally save the snapshot."""
    student, careers, weights = load_student(profile), load_careers(), load_weights()
    results = rank_careers(student, careers, weights)
    courses = Course.query.filter_by(is_active=True).all()
    for result in results:
        result.courses = suggest_courses(result, courses)
    if persist:
        save_snapshot(profile, results)
    return results


def save_snapshot(profile, results: list[CareerResult]) -> None:
    """Replace the student's saved recommendations with the latest calculation."""
    CareerRecommendation.query.filter_by(student_profile_id=profile.id).delete()
    now = utc_now()
    for result in results:
        db.session.add(
            CareerRecommendation(
                student_profile_id=profile.id,
                career_path_id=result.career.id,
                match_percentage=result.percent,
                explanation=result.explanation,
                matched_skills=", ".join(s.name for s in result.meets),
                missing_skills=", ".join(
                    [s.name for s in result.missing]
                    + [f"{s.name} (improve)" for s in result.improve]
                ),
                created_at=now,
            )
        )
    db.session.commit()


def format_salary(career: CareerData) -> str | None:
    if not career.salary_min or not career.salary_max:
        return None
    return (
        f"PKR {career.salary_min:,} to {career.salary_max:,} per month (sample figures)"
    )
