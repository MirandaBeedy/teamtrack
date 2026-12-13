"""Needs Attention: ended sessions that still have a Pending attendee."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from dashboard.queries import sessions_needing_attendance
from scheduling.models import SessionAttendee

A = SessionAttendee.Attendance


def at(hours):
    return timezone.now() + timedelta(hours=hours)


def titles(user):
    return sorted(s.title for s in sessions_needing_attendance(user))


@pytest.mark.django_db
def test_only_ended_active_sessions_with_an_active_pending_attendee_appear(
    supervisor, other_supervisor, employee
):
    teammate = make_user("emp-teammate", Profile.Role.EMPLOYEE, supervisor=supervisor)
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    outsider = make_user("emp-out", Profile.Role.EMPLOYEE, supervisor=other_supervisor)

    pending = make_session(supervisor, [employee], at(-3), at(-2), title="Pending")
    recorded = make_session(
        supervisor, [employee, teammate], at(-6), at(-5), title="Recorded"
    )
    recorded.attendees.filter(employee=employee).update(attendance=A.ATTENDED)
    recorded.attendees.filter(employee=teammate).update(attendance=A.ABSENT)
    make_session(
        supervisor, [teammate], at(-9), at(-8), title="Cancelled", status="cancelled"
    )
    make_session(supervisor, [teammate], at(-1), at(1), title="In progress")
    make_session(supervisor, [teammate], at(24), at(25), title="Future")
    # Only a departed (deactivated) employee is still Pending.
    left = make_session(
        supervisor, [teammate, departed], at(-12), at(-11), title="Departed only"
    )
    left.attendees.filter(employee=teammate).update(attendance=A.ATTENDED)
    departed.is_active = False
    departed.save()
    make_session(other_supervisor, [outsider], at(-3), at(-2), title="Other team")

    assert titles(supervisor) == ["Pending"]

    # Recording the last Pending attendee takes it off the list.
    pending.attendees.update(attendance=A.EXCUSED)
    assert titles(supervisor) == []


@pytest.mark.django_db
def test_employees_have_no_sessions_needing_attendance(supervisor, employee):
    make_session(supervisor, [employee], at(-3), at(-2))

    assert titles(employee) == []
