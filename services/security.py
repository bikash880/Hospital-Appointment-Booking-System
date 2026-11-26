"""
services/security.py - Role-based access control and CSRF protection.
"""
from functools import wraps
from urllib.parse import urlparse

from flask import flash, redirect, request, session, url_for
from flask_wtf.csrf import CSRFProtect

# CSRFProtect rejects any POST without a valid csrf_token (form field or
# X-CSRFToken header). Templates add it with {{ csrf_field() }}.
csrf = CSRFProtect()


def login_required(*roles):
    """Protect a route.

    @login_required()                 -> any logged-in user
    @login_required("admin")          -> admin only
    @login_required("doctor", "admin")-> either role
    """
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.full_path))
            if roles and session.get("role") not in roles:
                flash("You are not authorised to access that page.", "danger")
                return redirect(dashboard_url(session.get("role")))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def dashboard_url(role):
    """Home page of each role."""
    return {
        "patient": url_for("patient.dashboard"),
        "doctor": url_for("doctor.dashboard"),
        "admin": url_for("admin.dashboard"),
    }.get(role, url_for("main.index"))


def safe_next(target):
    """Only allow redirects to paths on this site (prevents open redirects)."""
    if not target:
        return None
    parts = urlparse(target)
    if parts.scheme or parts.netloc or not target.startswith("/"):
        return None
    return target
