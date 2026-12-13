"""Pending attendance counts only for active attendees (Phase 10 decision).

Deactivated attendees' records are kept and can still be recorded.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling.models import SessionAttendee

LIST = reverse("scheduling:list")


@pytest.mark.django_db
def test_a_departed_attendees_pending_status_raises_no_badge_or_filter_match(
    client, supervisor, employee
):
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    now = timezone.now()
    session = make_session(
        supervisor,
        [employee, departed],
        now - timedelta(hours=3),
        now - timedelta(hours=2),
    )
    SessionAttendee.objects.filter(session=session, employee=employee).update(
        attendance=SessionAttendee.Attendance.ATTENDED
    )
    departed.is_active = False
    departed.save()
    client.force_login(supervisor)

    past = client.get(f"{LIST}?show=past")
    needs = client.get(f"{LIST}?show=needs_attendance")
    detail = client.get(reverse("scheduling:detail", args=[session.pk]))

    assert "data-needs-attendance" not in past.text
    assert list(needs.context["sessions"]) == []
    assert SessionAttendee.objects.filter(session=session).count() == 2
    assert reverse("scheduling:attendance", args=[session.pk]) in detail.text
