from app.constants import ROLE_ADMIN, ROLE_EMPLOYER, ROLE_STUDENT


_ROLE_LABELS = {
    ROLE_STUDENT: "Student workspace",
    ROLE_EMPLOYER: "Employer workspace",
    ROLE_ADMIN: "Admin workspace",
}


def role_label(role: str | None) -> str:
    """Return a display label for a known role or a neutral visitor label."""
    return _ROLE_LABELS.get(role, "CareerGuide")
