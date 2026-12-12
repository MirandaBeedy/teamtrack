"""Behavior 2 (TDD): attendance only at or after the end, never when cancelled.

Only the supervisor who owns the session records or corrects attendance.
The clock is set with a patched ``timezone.now`` so the boundary is exact.
"""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling import services
from scheduling.models import SessionAttendee, TrainingSession

ATTENDED = SessionAttendee.Attendance.ATTENDED
ABSENT = SessionAttendee.Attendance.ABSENT
PENDING = SessionAttendee.Attendance.PENDING


def clock(moment):
    """Pretend the current time is ``moment``."""
    return patch("django.utils.timezone.now", return_value=moment)


def attendance(session):
    return dict(session.attendees.values_list("employee__username", "attendance"))


def transfer(employee, new_supervisor):
    employee.profile.supervisor = new_supervisor
    employee.profile.full_clean()
    employee.profile.save()


@pytest.fixture
def second(supervisor):
    return make_user("emp-second", Profile.Role.EMPLOYEE, supervisor=supervisor)


@pytest.fixture
def session(supervisor, employee, second):
    """A group session from 10:00 to 11:00 tomorrow (Central)."""
    start = timezone.localtime() + timedelta(days=1)
    start = start.replace(hour=10, minute=0, second=0, microsecond=0)
    return make_session(
        supervisor, [employee, second], start, start + timedelta(hours=1)
    )


def statuses_for(session, value):
    return {attendee.pk: value for attendee in session.attendees.all()}


def post_data(session, value):
    return {f"attendee_{a.pk}": value for a in session.attendees.all()}


def cancel(session):
    TrainingSession.objects.filter(pk=session.pk).update(
        status=TrainingSession.Status.CANCELLED, cancelled_at=timezone.now()
    )


# --- Timing -------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "offset",
    [
        timedelta(hours=-2),  # not started yet
        timedelta(minutes=-30),  # in progress
        timedelta(microseconds=-1),  # the last moment before the end
    ],
    ids=["before-start", "in-progress", "just-before-end"],
)
def test_attendance_is_refused_before_the_session_ends(supervisor, session, offset):
    with clock(session.end + offset), pytest.raises(services.SessionActionRefused):
        services.record_attendance(session, supervisor, statuses_for(session, ATTENDED))

    assert set(attendance(session).values()) == {PENDING}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "offset", [timedelta(0), timedelta(days=3)], ids=["exactly-at-end", "afterward"]
)
def test_attendance_is_allowed_at_and_after_the_end(supervisor, session, offset):
    with clock(session.end + offset):
        services.record_attendance(session, supervisor, statuses_for(session, ATTENDED))

    assert set(attendance(session).values()) == {ATTENDED}


@pytest.mark.django_db
def test_attendance_can_be_corrected_after_the_end(supervisor, session, employee):
    with clock(session.end + timedelta(hours=1)):
        services.record_attendance(session, supervisor, statuses_for(session, ATTENDED))
        mine = session.attendees.get(employee=employee)
        services.record_attendance(session, supervisor, {mine.pk: ABSENT})

    assert attendance(session)[employee.username] == ABSENT


# --- Cancelled sessions -------------------------------------------------


@pytest.mark.django_db
def test_attendance_is_refused_on_a_cancelled_session(supervisor, session):
    cancel(session)

    with (
        clock(session.end + timedelta(hours=1)),
        pytest.raises(services.SessionActionRefused),
    ):
        services.record_attendance(session, supervisor, statuses_for(session, ATTENDED))

    assert set(attendance(session).values()) == {PENDING}


@pytest.mark.django_db
def test_a_correction_is_refused_once_the_session_is_cancelled(supervisor, session):
    # Recorded before the cancel (state set directly), then cancelled.
    session.attendees.update(attendance=ATTENDED)
    cancel(session)

    with (
        clock(session.end + timedelta(hours=1)),
        pytest.raises(services.SessionActionRefused),
    ):
        services.record_attendance(session, supervisor, statuses_for(session, ABSENT))

    assert set(attendance(session).values()) == {ATTENDED}


# --- Who may record -----------------------------------------------------


@pytest.mark.django_db
def test_only_the_owning_supervisor_can_record_attendance(
    supervisor, other_supervisor, session, employee
):
    # employee now reports to other_supervisor, who can see the session
    # read-only but doesn't own it.
    transfer(employee, other_supervisor)

    with clock(session.end + timedelta(hours=1)):
        for user in (employee, other_supervisor):
            with pytest.raises(PermissionDenied):
                services.record_attendance(
                    session, user, statuses_for(session, ATTENDED)
                )

    assert set(attendance(session).values()) == {PENDING}


# --- Crafted POST requests ----------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("offset", "cancelled"),
    [
        (timedelta(minutes=-30), False),  # in progress
        (timedelta(hours=1), True),  # ended, but cancelled
    ],
    ids=["in-progress", "cancelled"],
)
def test_a_crafted_post_cannot_bypass_the_rules(
    client, supervisor, session, offset, cancelled
):
    if cancelled:
        cancel(session)
    client.force_login(supervisor)
    url = reverse("scheduling:attendance", args=[session.pk])

    with clock(session.end + offset):
        assert client.get(url).status_code == 403
        assert client.post(url, post_data(session, ATTENDED)).status_code == 403

    assert set(attendance(session).values()) == {PENDING}


@pytest.mark.django_db
def test_crafted_posts_from_anyone_but_the_owner_are_refused(
    client, supervisor, other_supervisor, session, employee
):
    url = reverse("scheduling:attendance", args=[session.pk])
    data = post_data(session, ATTENDED)
    outsider = make_user("sup-gamma", Profile.Role.SUPERVISOR)

    with clock(session.end + timedelta(hours=1)):
        # The attendee can see the session but can't record attendance.
        client.force_login(employee)
        assert client.post(url, data).status_code == 403
        # A supervisor with no link to the session can't even find it.
        client.force_login(outsider)
        assert client.post(url, data).status_code == 404
        # The attendee's new supervisor sees it read-only: still refused.
        transfer(employee, other_supervisor)
        client.force_login(other_supervisor)
        assert client.get(url).status_code == 403
        assert client.post(url, data).status_code == 403

    assert set(attendance(session).values()) == {PENDING}


@pytest.mark.django_db
def test_the_owner_can_record_attendance_by_post_after_the_end(
    client, supervisor, session
):
    client.force_login(supervisor)
    url = reverse("scheduling:attendance", args=[session.pk])

    with clock(session.end):
        response = client.post(url, post_data(session, ATTENDED))

    assert response.status_code == 302
    assert set(attendance(session).values()) == {ATTENDED}
