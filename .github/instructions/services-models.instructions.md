---
applyTo: "app/services/**/*.py,app/models/**/*.py"
---
- Models: SQLAlchemy only. Define PKs, FKs with sensible `ondelete`, NOT NULL, UNIQUE and indexes on search/filter columns. Must work on SQLite and MySQL. Every schema change needs a Flask-Migrate migration.
- Services are plain Python functions or classes with no Flask request/response objects, so they can be unit-tested. Add type hints and docstrings.
- Recommendation engine: weights come from the `engine_weights` table (defaults skills 0.50, interests 0.20, degree 0.15, soft 0.10, preferred field 0.05). Return match %, matched skills, missing skills, course suggestions and a "why this matched" explanation.
- External API calls go through `api_client.py` only, with timeout, cache and fallback.
