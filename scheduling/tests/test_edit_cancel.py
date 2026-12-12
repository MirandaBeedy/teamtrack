"""Editing, rescheduling and cancelling a session."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling import services
from scheduling.models import TrainingSession


def soon(hours):
    """A time rounded to the minute, ``hours`` from now."""
    return (timezone.now() + timedelta(hours=hours)).replace(second=0, microsecond=0)


def edit_url(session):
    return reverse("scheduling:edit", args=[session.pk])


def cancel_url(session):
    return reverse("scheduling:cancel", args=[session.pk])


def form_data(session, *attendees, start=None, end=None, **overrides):
    start = timezone.localtime(start or session.start)
    end = timezone.localtime(end or session.end)
    data = {
        "title": session.title,
        "date": start.date().isoformat(),
        "start_time": start.strftime("%H:%M"),
        "end_time": end.strftime("%H:%M"),
        "location": session.location,
        "attendees": [a.pk for a in attendees],
        "notes": session.notes,
    }
    data.update(overrides)
    return data


@pytest.fixture
def second(supervisor):
    return make_user("emp-second", Profile.Role.EMPLOYEE, supervisor=supervisor)


@pytest.fixture
def session(supervisor, employee):
    start = timezone.localtime(soon(48)).replace(hour=10, minute=0)
    return make_session(supervisor, [employee], start, start + timedelta(hours=1))


def snapshot(session):
    return (
        TrainingSession.objects.values().get(pk=session.pk),
        list(session.attendees.order_by("pk").values()),
    )


# --- Editing --------------------------------------------------------------


@pytest.mark.django_db
def test_the_owner_edits_reschedules_and_changes_attendees(
    client, supervisor, employee, second, session
):
    client.force_login(supervisor)
    form = client.get(edit_url(session))
    assert form.status_code == 200
    assert form.context["form"].initial["title"] == session.title

    new_start = session.start + timedelta(days=1, hours=2)
    response = client.post(
        edit_url(session),
        form_data(
            session,
            second,
            start=new_start,
            end=new_start + timedelta(minutes=90),
            title="Escalation practice, part 2",
            location="https://meet.example.com/abc",
        ),
    )

    assert response.status_code == 302
    session.refresh_from_db()
    assert session.title == "Escalation practice, part 2"
    assert (session.start, session.end) == (
        new_start,
        new_start + timedelta(minutes=90),
    )
    assert session.location == "https://meet.example.com/abc"
    assert list(session.attendees.values_list("employee", flat=True)) == [second.pk]


@pytest.mark.django_db
def test_an_edit_keeps_existing_attendance_rows(supervisor, employee, second, session):
    original = session.attendees.get()

    services.update_session(
        session,
        supervisor,
        title=session.title,
        start=session.start,
        end=session.end,
        location=session.location,
        attendees=[employee, second],
    )

    assert session.attendees.count() == 2
    assert session.attendees.filter(pk=original.pk).exists()


@pytest.mark.django_db
def test_an_edit_must_keep_one_attendee(client, supervisor, session):
    client.force_login(supervisor)
    before = snapshot(session)

    response = client.post(edit_url(session), form_data(session))

    assert response.status_code == 200
    assert response.context["form"].errors["attendees"]
    assert snapshot(session) == before


@pytest.mark.django_db
def test_an_edit_cant_move_a_session_into_the_past(
    client, supervisor, employee, session
):
    client.force_login(supervisor)
    before = snapshot(session)
    yesterday = timezone.now() - timedelta(days=1)

    response = client.post(
        edit_url(session),
        form_data(
            session, employee, start=yesterday, end=yesterday + timedelta(hours=1)
        ),
    )

    assert response.status_code == 200
    assert response.context["form"].errors["date"]
    assert snapshot(session) == before


@pytest.mark.django_db
def test_a_session_cant_be_edited_once_it_starts(client, supervisor, employee, session):
    client.force_login(supervisor)
    before = snapshot(session)

    with patch("django.utils.timezone.now", return_value=session.start):
        assert client.get(edit_url(session)).status_code == 403
        assert (
            client.post(edit_url(session), form_data(session, employee)).status_code
            == 403
        )
    assert snapshot(session) == before


@pytest.mark.django_db
def test_a_stale_edit_form_is_refused_after_a_cancel(
    client, supervisor, employee, session
):
    client.force_login(supervisor)
    assert client.get(edit_url(session)).status_code == 200
    services.cancel_session(session, supervisor)
    before = snapshot(session)

    response = client.post(
        edit_url(session), form_data(session, employee, title="Changed")
    )

    assert response.status_code == 403
    assert snapshot(session) == before


@pytest.mark.django_db
def test_the_service_refuses_a_stale_session_object(supervisor, employee, session):
    """The service re-reads the session, so an old copy can't slip through."""
    stale = TrainingSession.objects.get(pk=session.pk)
    services.cancel_session(session, supervisor)

    with pytest.raises(services.SessionActionRefused):
        services.update_session(
            stale,
            supervisor,
            title="Changed",
            start=stale.start,
            end=stale.end,
            location=stale.location,
            attendees=[employee],
        )


# --- Cancelling -----------------------------------------------------------


@pytest.mark.django_db
def test_the_owner_cancels_and_the_history_is_kept(
    client, supervisor, employee, session
):
    client.force_login(supervisor)
    assert client.get(cancel_url(session)).status_code == 200

    response = client.post(cancel_url(session))

    assert response.status_code == 302
    session.refresh_from_db()
    assert session.status == TrainingSession.Status.CANCELLED
    assert session.cancelled_at is not None
    assert list(session.attendees.values_list("employee", flat=True)) == [employee.pk]
    html = client.get(reverse("scheduling:detail", args=[session.pk])).content.decode()
    assert "line-through" in html
    assert ">Cancelled</span>" in html
    cancelled_list = client.get(reverse("scheduling:list") + "?show=cancelled")
    assert session in cancelled_list.context["sessions"]


@pytest.mark.django_db
def test_cancelling_twice_is_refused(client, supervisor, session):
    client.force_login(supervisor)
    client.post(cancel_url(session))
    before = snapshot(session)

    assert client.get(cancel_url(session)).status_code == 403
    assert client.post(cancel_url(session)).status_code == 403
    assert snapshot(session) == before


@pytest.mark.django_db
def test_a_session_cant_be_cancelled_once_it_starts(client, supervisor, session):
    client.force_login(supervisor)
    before = snapshot(session)

    with patch("django.utils.timezone.now", return_value=session.start):
        assert client.post(cancel_url(session)).status_code == 403
    assert snapshot(session) == before


@pytest.mark.django_db
def test_a_cancelled_session_never_conflicts_and_can_be_rebooked(
    supervisor, employee, session
):
    services.cancel_session(session, supervisor)

    rebooked = services.create_session(
        supervisor,
        title="Rebooked",
        start=session.start,
        end=session.end,
        location="Room",
        attendees=[employee],
    )

    assert rebooked.pk != session.pk
    assert TrainingSession.objects.count() == 2


# --- Who may edit or cancel -----------------------------------------------


@pytest.mark.django_db
def test_only_the_owner_can_edit_or_cancel(
    client, supervisor, other_supervisor, employee, session
):
    data = form_data(session, employee, title="Changed")
    outsider = make_user("sup-gamma", Profile.Role.SUPERVISOR)
    before = snapshot(session)

    # The attendee sees the session but can't change it.
    client.force_login(employee)
    for url in (edit_url(session), cancel_url(session)):
        assert client.get(url).status_code == 403
        assert client.post(url, data).status_code == 403
    # A supervisor with no link to the session can't find it.
    client.force_login(outsider)
    for url in (edit_url(session), cancel_url(session)):
        assert client.get(url).status_code == 404
        assert client.post(url, data).status_code == 404
    # The attendee's new supervisor sees it read-only.
    employee.profile.supervisor = other_supervisor
    employee.profile.full_clean()
    employee.profile.save()
    client.force_login(other_supervisor)
    for url in (edit_url(session), cancel_url(session)):
        assert client.get(url).status_code == 403
        assert client.post(url, data).status_code == 403
    with pytest.raises(PermissionDenied):
        services.cancel_session(session, other_supervisor)

    assert snapshot(session) == before


@pytest.mark.django_db
def test_an_edit_refuses_people_from_another_team(
    supervisor, other_supervisor, employee, session
):
    outsider = make_user("outsider", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    before = snapshot(session)

    with pytest.raises(ValidationError):
        services.update_session(
            session,
            supervisor,
            title=session.title,
            start=session.start,
            end=session.end,
            location=session.location,
            attendees=[employee, outsider],
        )

    assert snapshot(session) == before
