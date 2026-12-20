# Recommendation engine (rule-based)

CareerGuide ranks careers with a **transparent weighted-scoring algorithm. It is not a machine-learning model.**
Every number a student sees can be reproduced by hand from the weights in the database and the rules below.
Code: `app/services/recommendation.py` (scoring), `app/services/recommendation_rules.py` (rules data).

## Formula

```
percent = 100 x ( w_skill    x technical_skill_match
                + w_interest x interest_match
                + w_degree   x degree_relevance
                + w_soft     x soft_skill_match
                + w_pref     x preferred_field_match )
```

Each component is a number between 0 and 1. The weights are stored in the `engine_weights` table
(defaults 0.50, 0.20, 0.15, 0.10, 0.05) and an administrator can change them at `/admin/engine-weights`
(they must add up to 1.00; every change is written to `audit_log`).

## Components

| Component | How it is calculated |
|---|---|
| Technical skills | For every technical skill the career requires: credit = `min(student level / required level, 1)`. Result = sum(weight x credit) / sum(weight). |
| Soft skills | Same formula over the career's soft skills. |
| Interests | Share of the student's interests (at most 3 are counted) found in the career's title, category, description or required skill names. |
| Degree | 1.0 if the degree text contains a "strong" keyword for the career's category, 0.5 for a "related" keyword, otherwise 0. |
| Preferred field | 1 if the student's preferred field equals the career's category, otherwise 0. |

Skills are then split into: **met** (level reaches the requirement), **improve** (has the skill, lower level) and
**missing**. Courses are suggested for the most heavily weighted technical gaps, using a skill-to-course-category
table, with course titles that name the skill ranked first.

## Worked example (also a unit test: `test_score_matches_the_hand_calculation`)

Career: Data Analyst, requires Python (weight 2), SQL (1), Teamwork (1), Communication (1), all at level 3.
Student: Python 3, SQL 1, Teamwork 3, no Communication; interest "data"; degree "BS Computer Science"; preferred field "Data".

```
technical = (2 x 1 + 1 x 1/3) / 3 = 0.7778      soft = (1 x 1 + 1 x 0) / 2 = 0.5
interest  = 1 matched / min(1, 3) = 1.0          degree = strong = 1.0       preferred = 1.0
percent   = 100 x (0.50 x 0.7778 + 0.20 + 0.15 + 0.10 x 0.5 + 0.05) = 83.9
```

## Limitations (be upfront about these in the viva)

- Interest matching is keyword based: it does not understand synonyms ("apps" does not match "mobile").
- Degree rules and the skill-to-course table are small hand-written lists in `recommendation_rules.py`.
- Careers, skills, salaries and courses are **sample data**; salaries are illustrative PKR figures.
- Required levels are all 3 in the sample data, so "level 5" cannot earn more than level 3.
- There is no learning from outcomes: the engine never changes its own weights.
