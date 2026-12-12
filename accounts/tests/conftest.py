"""Fixtures shared by the accounts admin tests (transfer and deactivation)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Profile
from conftest import User, make_session, make_user
from scheduling.models import SessionAttendee


def hours_from_now(hours):
    return (timezone.now() + timedelta(hours=hours)).replace(second=0, microsecond=0)


A = SessionAttendee.Attendance


@pytest.fixture
def site_admin(db):
    return User.objects.create_superuser(username="site-admin", password="x-pass-123")


@pytest.fixture
def teammate(supervisor):
    return make_user(
        "emp-teammate",
        Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        first_name="Terry",
        last_name="Teammate",
    )


@pytest.fixture
def third_supervisor(db):
    return make_user("sup-gamma", Profile.Role.SUPERVISOR)


@pytest.fixture
def sessions(supervisor, third_supervisor, employee, teammate):
    """``supervisor`` owns the employee's sessions, plus one from sup-gamma
    left over from an earlier reporting line (outside this transfer's scope).
    """
    past = make_session(
        supervisor,
        [employee, teammate],
        hours_from_now(-49),
        hours_from_now(-48),
        title="Past huddle",
    )
    past.attendees.filter(employee=employee).update(attendance=A.ATTENDED)
    past.attendees.filter(employee=teammate).update(attendance=A.ABSENT)
    return {
        "past": past,
        "future_group": make_session(
            supervisor,
            [employee, teammate],
            hours_from_now(48),
            hours_from_now(49),
            title="Future group",
        ),
        "future_individual": make_session(
            supervisor,
            [employee],
            hours_from_now(72),
            hours_from_now(73),
            title="Future one-to-one",
        ),
        "other_owner": make_session(
            third_supervisor,
            [employee],
            hours_from_now(96),
            hours_from_now(97),
            title="Sup-gamma's session",
        ),
    }
