"""Shared scoping helpers. Every app view decides access through these.

Access always follows the employee's *current* supervisor, so a transfer moves
access immediately. Inactive (deactivated) employees stay in scope for their
supervisor, so history and the directory's inactive filter keep working;
callers that want only active employees filter on ``is_active`` themselves.
"""

from django.contrib.auth import get_user_model

from .models import Profile

User = get_user_model()


def visible_employees(user):
    """Employees (as User rows) that ``user`` may reach.

    A supervisor sees their current direct reports, active or not. An employee
    sees only themself. Anyone else sees nobody.
    """
    employees = User.objects.filter(profile__role=Profile.Role.EMPLOYEE)
    profile = getattr(user, "profile", None)
    if profile is None:
        return employees.none()
    if profile.role == Profile.Role.SUPERVISOR:
        return employees.filter(profile__supervisor=user)
    return employees.filter(pk=user.pk)
