"""Bad attendance input never causes a partial write or touches another session."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling import services
from scheduling.models import SessionAttendee

ATTENDED = SessionAttendee.Attendance.ATTENDED
PENDING = SessionAttendee.Attendance.PENDING


@pytest.fixture
def ended(supervisor, employee):
    """Two past sessions, so one can be targeted from the other."""
    second = make_user("emp-second", Profile.Role.EMPLOYEE, supervisor=supervisor)
    start = timezone.now() - timedelta(days=2)
    session = make_session(
        supervisor, [employee, second], start, start + timedelta(hours=1)
    )
    other = make_session(
        supervisor,
        [employee],
        start + timedelta(hours=2),
        start + timedelta(hours=3),
        title="Other session",
    )
    return session, other


def all_statuses():
    return set(SessionAttendee.objects.values_list("attendance", flat=True))


@pytest.mark.django_db
def test_an_attendee_from_another_session_changes_nothing(supervisor, ended):
    session, other = ended
    statuses = {a.pk: ATTENDED for a in session.attendees.all()}
    statuses[other.attendees.get().pk] = ATTENDED

    with pytest.raises(ValidationError):
        services.record_attendance(session, supervisor, statuses)

    assert all_statuses() == {PENDING}


@pytest.mark.django_db
def test_an_invalid_value_changes_nothing(supervisor, ended):
    session, _ = ended
    first, second = session.attendees.all()

    with pytest.raises(ValidationError):
        services.record_attendance(
            session, supervisor, {first.pk: ATTENDED, second.pk: "present"}
        )

    assert all_statuses() == {PENDING}


@pytest.mark.django_db
def test_a_crafted_post_with_bad_values_changes_nothing(client, supervisor, ended):
    session, other = ended
    first, second = session.attendees.all()
    client.force_login(supervisor)
    url = reverse("scheduling:attendance", args=[session.pk])

    response = client.post(
        url,
        {
            f"attendee_{first.pk}": ATTENDED,
            f"attendee_{second.pk}": "present",
            # A field for another session's attendee is ignored.
            f"attendee_{other.attendees.get().pk}": ATTENDED,
        },
    )

    assert response.status_code == 200
    assert all_statuses() == {PENDING}


@pytest.mark.django_db
def test_the_service_rechecks_the_clock_inside_its_transaction(supervisor, employee):
    """A form opened after the end still can't save if the clock says otherwise."""
    start = timezone.now() + timedelta(hours=1)
    session = make_session(supervisor, [employee], start, start + timedelta(hours=1))

    with (
        patch("django.utils.timezone.now", return_value=session.start),
        pytest.raises(services.SessionActionRefused),
    ):
        services.record_attendance(
            session, supervisor, {session.attendees.get().pk: ATTENDED}
        )

    assert all_statuses() == {PENDING}
