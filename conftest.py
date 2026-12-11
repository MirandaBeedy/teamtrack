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


def make_coaching_record(employee, author, *, acknowledged=False, **fields):
    """Create a validated coaching record directly, bypassing the services.

    ``acknowledged=True`` gives a shared record the employee acknowledged
    with a comment.
    """
    from django.utils import timezone

    from coaching.models import CoachingRecord

    values = {
        "record_type": CoachingRecord.RecordType.COACHING,
        "conversation_date": timezone.localdate(),
        "notes": "Original discussion notes.",
        "status": CoachingRecord.Status.SHARED
        if acknowledged
        else CoachingRecord.Status.DRAFT,
        **fields,
    }
    record = CoachingRecord(employee=employee, author=author, **values)
    if acknowledged:
        record.acknowledged_at = timezone.now()
        record.employee_comment = "I reviewed this."
    record.full_clean()
    record.save()
    return record


@pytest.fixture
def supervisor(db):
    return make_user("sup-alpha", Profile.Role.SUPERVISOR)


@pytest.fixture
def other_supervisor(db):
    return make_user("sup-beta", Profile.Role.SUPERVISOR)


@pytest.fixture
def employee(supervisor):
    return make_user("emp-alpha", Profile.Role.EMPLOYEE, supervisor=supervisor)
