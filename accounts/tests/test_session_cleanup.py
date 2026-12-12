"""The shared cleanup that deactivation and transfer run on sessions."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from accounts import services
from accounts.models import Profile
from conftest import make_session, make_user
from scheduling.models import SessionAttendee, TrainingSession


def hours_from_now(hours):
    return (timezone.now() + timedelta(hours=hours)).replace(second=0, microsecond=0)


@pytest.fixture
def teammate(supervisor):
    return make_user("emp-teammate", Profile.Role.EMPLOYEE, supervisor=supervisor)


@pytest.mark.django_db
def test_cleanup_leaves_future_sessions_keeps_history_and_cancels_emptied_ones(
    supervisor, employee, teammate
):
    future_group = make_session(
        supervisor, [employee, teammate], hours_from_now(48), hours_from_now(49)
    )
    future_individual = make_session(
        supervisor, [employee], hours_from_now(72), hours_from_now(73)
    )
    past = make_session(
        supervisor, [employee], hours_from_now(-49), hours_from_now(-48)
    )
    SessionAttendee.objects.filter(session=past).update(
        attendance=SessionAttendee.Attendance.ATTENDED
    )
    in_progress = make_session(
        supervisor, [employee], hours_from_now(-1), hours_from_now(1)
    )
    already_cancelled = make_session(
        supervisor,
        [employee],
        hours_from_now(96),
        hours_from_now(97),
        status=TrainingSession.Status.CANCELLED,
    )

    services.remove_from_future_sessions(employee)

    def attendee_ids(session):
        return set(session.attendees.values_list("employee_id", flat=True))

    # A future group session loses only this employee and stays scheduled.
    future_group.refresh_from_db()
    assert attendee_ids(future_group) == {teammate.pk}
    assert future_group.status == TrainingSession.Status.SCHEDULED
    assert not future_group.is_group

    # A future session left empty is cancelled and kept, never deleted.
    future_individual.refresh_from_db()
    assert attendee_ids(future_individual) == set()
    assert future_individual.status == TrainingSession.Status.CANCELLED
    assert future_individual.cancelled_at is not None

    # Past and in-progress sessions keep the employee and their attendance.
    assert past.attendees.get(employee=employee).attendance == "attended"
    assert attendee_ids(in_progress) == {employee.pk}
    in_progress.refresh_from_db()
    assert in_progress.status == TrainingSession.Status.SCHEDULED

    # Cancelled history is left exactly as it was.
    assert attendee_ids(already_cancelled) == {employee.pk}


# --- Regression coverage --------------------------------------------------


def state():
    """Every session and attendee row, for before/after comparisons."""
    return (
        list(TrainingSession.objects.order_by("pk").values()),
        list(SessionAttendee.objects.order_by("pk").values()),
    )


@pytest.mark.django_db
def test_repeating_the_cleanup_changes_nothing_more(supervisor, employee, teammate):
    make_session(
        supervisor, [employee, teammate], hours_from_now(48), hours_from_now(49)
    )
    make_session(supervisor, [employee], hours_from_now(72), hours_from_now(73))

    assert services.remove_from_future_sessions(employee) == (2, 1)
    after_first = state()

    assert services.remove_from_future_sessions(employee) == (0, 0)
    assert state() == after_first


@pytest.mark.django_db
def test_supervisor_scoped_cleanup_leaves_other_supervisors_sessions(
    supervisor, other_supervisor, employee
):
    own = make_session(supervisor, [employee], hours_from_now(48), hours_from_now(49))
    others = make_session(
        other_supervisor, [employee], hours_from_now(72), hours_from_now(73)
    )

    services.remove_from_future_sessions(employee, supervisor=supervisor)

    assert attendee_ids(own) == set()
    assert attendee_ids(others) == {employee.pk}
    others.refresh_from_db()
    assert others.status == TrainingSession.Status.SCHEDULED


@pytest.mark.django_db
def test_a_session_starting_exactly_now_is_not_future(supervisor, employee):
    now = hours_from_now(0)
    starting_now = make_session(supervisor, [employee], now, now + timedelta(hours=1))
    a_minute_later = make_session(
        supervisor,
        [employee],
        now + timedelta(minutes=1),
        now + timedelta(hours=2),
    )

    with patch("django.utils.timezone.now", return_value=now):
        services.remove_from_future_sessions(employee)

    starting_now.refresh_from_db()
    assert attendee_ids(starting_now) == {employee.pk}
    assert starting_now.status == TrainingSession.Status.SCHEDULED
    assert attendee_ids(a_minute_later) == set()


@pytest.mark.django_db
def test_other_attendees_and_their_attendance_are_untouched(
    supervisor, employee, teammate
):
    session = make_session(
        supervisor, [employee, teammate], hours_from_now(48), hours_from_now(49)
    )
    session.attendees.filter(employee=teammate).update(
        attendance=SessionAttendee.Attendance.EXCUSED
    )
    teammate_row = SessionAttendee.objects.values().get(
        session=session, employee=teammate
    )

    services.remove_from_future_sessions(employee)

    assert list(SessionAttendee.objects.filter(session=session).values()) == [
        teammate_row
    ]


@pytest.mark.django_db
def test_a_failure_during_cleanup_rolls_every_change_back(
    supervisor, employee, teammate
):
    make_session(
        supervisor, [employee, teammate], hours_from_now(48), hours_from_now(49)
    )
    make_session(supervisor, [employee], hours_from_now(72), hours_from_now(73))
    before = state()

    # Fails while cancelling the emptied session, after attendee rows were
    # already deleted in the same transaction.
    with patch.object(TrainingSession, "save", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            services.remove_from_future_sessions(employee)

    assert state() == before


def attendee_ids(session):
    return set(session.attendees.values_list("employee_id", flat=True))
