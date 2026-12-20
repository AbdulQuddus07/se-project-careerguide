---
applyTo: "tests/**/*.py"
---
- Use pytest fixtures with an in-memory SQLite database created fresh per test.
- Name tests `test_<behaviour>`. One behaviour per test. Use hand-calculated expected values for the recommendation engine.
- Cover the unhappy paths: wrong role, not logged in, someone else's record, invalid input, oversized or wrong-type upload.
- Security tests live in `tests/security/`.
