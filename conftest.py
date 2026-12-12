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


def make_course(created_by, *, material=None, **fields):
    """Create a validated course directly. ``material`` is an uploaded file."""
    from training.models import Course

    values = {
        "title": "Handling Escalations",
        "description": "How to take ownership of an escalated case.",
        "estimated_minutes": 45,
        **fields,
    }
    course = Course(created_by=created_by, **values)
    if material is not None:
        course.material = material
    course.full_clean()
    course.save()
    return course


@pytest.fixture(autouse=True)
def protected_media_in_tmp(settings, tmp_path):
    """Store course materials in a temporary folder, never in protected_media/."""
    settings.PROTECTED_MEDIA_ROOT = tmp_path / "protected_media"
    return settings.PROTECTED_MEDIA_ROOT


@pytest.fixture
def supervisor(db):
    return make_user("sup-alpha", Profile.Role.SUPERVISOR)


@pytest.fixture
def other_supervisor(db):
    return make_user("sup-beta", Profile.Role.SUPERVISOR)


@pytest.fixture
def employee(supervisor):
    return make_user("emp-alpha", Profile.Role.EMPLOYEE, supervisor=supervisor)


def make_assignment(employee, course, assigned_by, **fields):
    """Create a validated training assignment directly, bypassing the services."""
    from datetime import timedelta

    from django.utils import timezone

    from training.models import TrainingAssignment

    values = {"due_date": timezone.localdate() + timedelta(days=14), **fields}
    assignment = TrainingAssignment(
        employee=employee, course=course, assigned_by=assigned_by, **values
    )
    assignment.full_clean()
    assignment.save()
    return assignment


def make_goal(employee, created_by, **fields):
    """Create a validated goal directly, bypassing the services.

    A completed or cancelled ``status`` also gets a closing time.
    """
    from datetime import timedelta

    from django.utils import timezone

    from goals.models import Goal

    values = {
        "title": "Lead a team huddle",
        "description": "Plan and run one weekly huddle.",
        "target_date": timezone.localdate() + timedelta(days=30),
        "status": Goal.Status.ACTIVE,
        **fields,
    }
    if values["status"] != Goal.Status.ACTIVE:
        values.setdefault("closed_at", timezone.now())
    goal = Goal(employee=employee, created_by=created_by, **values)
    goal.full_clean()
    goal.save()
    return goal


def make_session(supervisor, attendees, start, end, **fields):
    """Create a validated session directly, bypassing the services.

    Skips the overlap check and the no-past-start rule, so tests can set up
    any existing booking. A cancelled ``status`` also gets a cancel time.
    """
    from django.utils import timezone

    from scheduling.models import SessionAttendee, TrainingSession

    values = {
        "title": "Escalation practice",
        "location": "Room 2B",
        "status": TrainingSession.Status.SCHEDULED,
        **fields,
    }
    if values["status"] == TrainingSession.Status.CANCELLED:
        values.setdefault("cancelled_at", timezone.now())
    session = TrainingSession(supervisor=supervisor, start=start, end=end, **values)
    session.full_clean()
    session.save()
    for employee in attendees:
        attendee = SessionAttendee(session=session, employee=employee)
        attendee.full_clean()
        attendee.save()
    return session
