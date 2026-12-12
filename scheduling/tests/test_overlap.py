"""Behavior 1 (TDD): the scheduling service refuses overlapping bookings.

A conflict is any active (non-cancelled) session for the same person that
starts before the new end and ends after the new start. Back-to-back is
allowed, and the session being edited is ignored.
"""

from datetime import datetime, time, timedelta

import pytest
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling import services
from scheduling.models import TrainingSession

TITLE = "Escalation practice"


def at(hour, minute=0, days=3):
    """An aware Central datetime ``days`` from today."""
    day = timezone.localdate() + timedelta(days=days)
    return datetime.combine(
        day, time(hour, minute), tzinfo=timezone.get_current_timezone()
    )


def all_messages(error):
    return [message for messages in error.message_dict.values() for message in messages]


def transfer(employee, new_supervisor):
    employee.profile.supervisor = new_supervisor
    employee.profile.full_clean()
    employee.profile.save()


def book(supervisor, attendees, start, end, **fields):
    values = {"title": "New session", "location": "Room 4", **fields}
    return services.create_session(
        supervisor, start=start, end=end, attendees=attendees, **values
    )


@pytest.fixture
def jordan(supervisor):
    return make_user(
        "jordan",
        Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        first_name="Jordan",
        last_name="Ellis",
    )


@pytest.fixture
def casey(supervisor):
    return make_user(
        "casey",
        Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        first_name="Casey",
        last_name="Brooks",
    )


@pytest.fixture
def existing(supervisor, jordan):
    """Jordan is booked 10:00-11:00."""
    return make_session(supervisor, [jordan], at(10), at(11), title=TITLE)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("start", "end"),
    [
        ((9, 30), (10, 30)),  # overlaps the start
        ((10, 30), (11, 30)),  # overlaps the end
        ((10, 15), (10, 45)),  # inside
        ((9, 0), (12, 0)),  # encloses
        ((10, 0), (11, 0)),  # identical
    ],
)
def test_an_overlapping_booking_is_refused_and_names_the_session(
    supervisor, jordan, existing, start, end
):
    with pytest.raises(ValidationError) as caught:
        book(supervisor, [jordan], at(*start), at(*end))

    messages = caught.value.message_dict["attendees"]
    assert len(messages) == 1
    assert "Jordan Ellis" in messages[0]
    assert TITLE in messages[0]
    assert TrainingSession.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(("start", "end"), [((9, 0), (10, 0)), ((11, 0), (12, 0))])
def test_back_to_back_sessions_are_allowed(supervisor, jordan, existing, start, end):
    session = book(supervisor, [jordan], at(*start), at(*end))

    assert session.pk is not None
    assert TrainingSession.objects.count() == 2


@pytest.mark.django_db
def test_cancelled_sessions_never_conflict(supervisor, jordan):
    make_session(
        supervisor,
        [jordan],
        at(10),
        at(11),
        status=TrainingSession.Status.CANCELLED,
    )

    session = book(supervisor, [jordan], at(10), at(11))

    assert session.pk is not None


@pytest.mark.django_db
def test_each_conflicting_employee_gets_their_own_error(
    supervisor, other_supervisor, jordan, casey
):
    free = make_user("free", Profile.Role.EMPLOYEE, supervisor=supervisor)
    make_session(supervisor, [jordan], at(10), at(11), title=TITLE)
    # Casey's conflict is a different session, so each error names its own.
    make_session(supervisor, [casey], at(10, 30), at(12), title="Quality review")

    with pytest.raises(ValidationError) as caught:
        book(supervisor, [jordan, casey, free], at(10, 30), at(11, 30))

    messages = caught.value.message_dict["attendees"]
    assert len(messages) == 2
    jordan_error = next(m for m in messages if "Jordan Ellis" in m)
    casey_error = next(m for m in messages if "Casey Brooks" in m)
    assert TITLE in jordan_error
    assert "Quality review" in casey_error
    assert TrainingSession.objects.count() == 2


@pytest.mark.django_db
def test_the_supervisor_cannot_run_two_sessions_at_once(supervisor, jordan, casey):
    make_session(supervisor, [jordan], at(10), at(11), title=TITLE)

    with pytest.raises(ValidationError) as caught:
        book(supervisor, [casey], at(10, 30), at(11, 30))

    messages = caught.value.message_dict[NON_FIELD_ERRORS]
    assert len(messages) == 1
    assert TITLE in messages[0]
    assert "attendees" not in caught.value.message_dict
    assert TrainingSession.objects.count() == 1


@pytest.mark.django_db
def test_a_conflict_with_another_supervisors_session_is_refused_without_its_details(
    supervisor, other_supervisor, jordan
):
    # Jordan was booked by their previous supervisor, alongside someone from
    # that team, then transferred. Phase 8 will remove such future bookings;
    # until then the booking still blocks the time.
    transfer(jordan, other_supervisor)
    teammate = make_user(
        "teammate",
        Profile.Role.EMPLOYEE,
        supervisor=other_supervisor,
        first_name="Robin",
        last_name="Hale",
    )
    make_session(
        other_supervisor,
        [jordan, teammate],
        at(10),
        at(11),
        title=TITLE,
        location="Warehouse office 7",
        notes="Confidential: discuss the March incident.",
    )
    transfer(jordan, supervisor)

    with pytest.raises(ValidationError) as caught:
        book(supervisor, [jordan], at(10, 30), at(11, 30))

    messages = caught.value.message_dict["attendees"]
    assert len(messages) == 1
    assert "Jordan Ellis" in messages[0]
    text = " ".join(all_messages(caught.value))
    for private in ("Warehouse office 7", "Confidential", "Robin", "Hale"):
        assert private not in text
    assert TrainingSession.objects.count() == 1


@pytest.mark.django_db
def test_rescheduling_ignores_the_session_itself(supervisor, jordan):
    session = book(supervisor, [jordan], at(10), at(11))

    services.update_session(
        session,
        supervisor,
        title=session.title,
        start=at(10, 30),
        end=at(11, 30),
        location=session.location,
        attendees=[jordan],
    )

    session.refresh_from_db()
    assert (session.start, session.end) == (at(10, 30), at(11, 30))


@pytest.mark.django_db
def test_rescheduling_onto_another_booking_is_refused(supervisor, jordan, existing):
    session = book(supervisor, [jordan], at(13), at(14))

    with pytest.raises(ValidationError) as caught:
        services.update_session(
            session,
            supervisor,
            title=session.title,
            start=at(10, 30),
            end=at(11, 30),
            location=session.location,
            attendees=[jordan],
        )

    assert TITLE in caught.value.message_dict["attendees"][0]
    session.refresh_from_db()
    assert (session.start, session.end) == (at(13), at(14))


@pytest.mark.django_db
def test_adding_an_attendee_who_is_booked_elsewhere_is_refused(
    supervisor, other_supervisor, jordan, casey
):
    # Casey was booked 13:30-14:30 by their previous supervisor before moving
    # to this team, so only the attendee rule (not the supervisor's own
    # calendar) is involved.
    transfer(casey, other_supervisor)
    make_session(other_supervisor, [casey], at(13, 30), at(14, 30), title=TITLE)
    transfer(casey, supervisor)
    session = book(supervisor, [jordan], at(13), at(14))

    with pytest.raises(ValidationError) as caught:
        services.update_session(
            session,
            supervisor,
            title=session.title,
            start=session.start,
            end=session.end,
            location=session.location,
            attendees=[jordan, casey],
        )

    messages = caught.value.message_dict["attendees"]
    assert len(messages) == 1
    assert "Casey Brooks" in messages[0]
    assert TITLE in messages[0]
    assert list(session.attendees.values_list("employee", flat=True)) == [jordan.pk]
