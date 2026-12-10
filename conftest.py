"""Project-wide pytest fixtures.

Shared test data lives here as plain fixtures. Tests never invoke the seed
command except in the seed's own tests.
"""

import pytest
from django.contrib.auth import get_user_model

from accounts.models import Profile

User = get_user_model()


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    """Hash passwords quickly in tests only. config/settings.py is unchanged."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def make_user(username, role, supervisor=None, employee_id=None, **user_fields):
    """Create a User and a valid, saved Profile in one step."""
    user = User.objects.create_user(
        username=username, password=f"{username}-pass-123", **user_fields
    )
    profile = Profile(
        user=user,
        role=role,
        supervisor=supervisor,
        employee_id=employee_id or f"E-{username}",
        job_title="Team Lead" if role == Profile.Role.SUPERVISOR else "Analyst",
    )
    profile.full_clean()
    profile.save()
    return user


@pytest.fixture
def supervisor(db):
    return make_user("sup-alpha", Profile.Role.SUPERVISOR)


@pytest.fixture
def other_supervisor(db):
    return make_user("sup-beta", Profile.Role.SUPERVISOR)


@pytest.fixture
def employee(supervisor):
    return make_user("emp-alpha", Profile.Role.EMPLOYEE, supervisor=supervisor)
