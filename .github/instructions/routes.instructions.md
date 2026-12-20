---
applyTo: "app/routes/**/*.py"
---
- Routes only handle the request: validate the form, call a service, flash a message, render or redirect. Put business logic in `app/services/`.
- Every protected route has `@login_required` and `@role_required(...)`. For single-record routes, also verify ownership and return 403 or 404 when it does not match.
- Use Flask-WTF forms for all POST data. Delete/status-change actions are POST with a CSRF token.
- Use the ORM only. No raw SQL strings built from user input.
- Paginate list views. Redirect after a successful POST (PRG pattern).
- Use constants from `app/constants.py` for roles and statuses.
- Log unexpected errors; show generic messages to the user.
