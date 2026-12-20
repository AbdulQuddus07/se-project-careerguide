from collections.abc import Callable
from functools import wraps
from typing import Any

from flask import abort, flash, redirect, url_for
from flask_login import current_user, login_required


def role_required(*allowed_roles: str) -> Callable:
    """Require authentication and one of the specified user roles."""
    if not allowed_roles:
        raise ValueError("At least one role must be supplied.")

    def decorator(view_function: Callable) -> Callable:
        @wraps(view_function)
        @login_required
        def wrapped_view(*args: Any, **kwargs: Any) -> Any:
            if current_user.role not in allowed_roles:
                abort(403)
            return view_function(*args, **kwargs)

        return wrapped_view

    return decorator


def verified_employer_required(view_function: Callable) -> Callable:
    """Employers must be verified by an administrator before they can manage listings."""
    from app.constants import ROLE_EMPLOYER

    @wraps(view_function)
    @role_required(ROLE_EMPLOYER)
    def wrapped_view(*args: Any, **kwargs: Any) -> Any:
        if not current_user.is_verified:
            flash(
                "Your company account must be verified by an administrator before you can post.",
                "warning",
            )
            return redirect(url_for("employer.dashboard"))
        return view_function(*args, **kwargs)

    return wrapped_view
