"""Scheduling a session: required fields, attendees, times and prefills."""

import re
from datetime import datetime, time, timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_assignment, make_course, make_session, make_user
from scheduling import services
from scheduling.models import SessionAttendee, TrainingSession

NEW = reverse("scheduling:new")


def day(days=3):
    return timezone.localdate() + timedelta(days=days)


def at(hour, minute=0, days=3):
    return datetime.combine(
        day(days), time(hour, minute), tzinfo=timezone.get_current_timezone()
    )


def form_data(*attendees, **overrides):
    data = {
        "title": "Escalation practice",
        "date": day().isoformat(),
        "start_time": "10:00",
        "end_time": "11:00",
        "location": "Room 2B",
        "attendees": [a.pk for a in attendees],
        "notes": "",
    }
    data.update(overrides)
    return data


def errors(response):
    form = response.context["form"]
    return [m for messages in form.errors.values() for m in messages]


# --- Creating through the page -------------------------------------------


@pytest.mark.django_db
def test_a_supervisor_schedules_a_session(client, supervisor, employee):
    client.force_login(supervisor)

    response = client.post(NEW, form_data(employee, notes="  Bring headsets.  "))

    session = TrainingSession.objects.get()
    assert response.status_code == 302
    assert response.url == reverse("scheduling:detail", args=[session.pk])
    assert session.supervisor == supervisor
    assert session.status == TrainingSession.Status.SCHEDULED
    assert session.cancelled_at is None
    assert (session.start, session.end) == (at(10), at(11))
    assert session.notes == "Bring headsets."
    attendee = session.attendees.get()
    assert attendee.employee == employee
    assert attendee.attendance == SessionAttendee.Attendance.PENDING


@pytest.mark.django_db
@pytest.mark.parametrize(
    "field", ["title", "date", "start_time", "end_time", "location", "attendees"]
)
def test_required_fields(client, supervisor, employee, field):
    client.force_login(supervisor)
    data = form_data(employee)
    data.pop(field)

    response = client.post(NEW, data)

    assert response.status_code == 200
    assert response.context["form"].errors[field]
    assert not TrainingSession.objects.exists()


@pytest.mark.django_db
def test_at_least_one_attendee_is_required(client, supervisor):
    client.force_login(supervisor)

    response = client.post(NEW, form_data())

    assert "Choose at least one attendee." in errors(response)
    with pytest.raises(ValidationError) as caught:
        services.create_session(
            supervisor,
            title="T",
            start=at(10),
            end=at(11),
            location="Room",
            attendees=[],
        )
    assert "attendees" in caught.value.message_dict
    assert not TrainingSession.objects.exists()


@pytest.mark.django_db
def test_only_the_supervisors_own_active_employees_can_attend(
    client, supervisor, other_supervisor, employee
):
    outsider = make_user("outsider", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    former = make_user("former", Profile.Role.EMPLOYEE, supervisor=supervisor)
    former.is_active = False
    former.save()
    client.force_login(supervisor)

    for person in (outsider, former):
        # A crafted POST: neither person is offered on the form.
        response = client.post(NEW, form_data(employee, person))
        assert response.status_code == 200
        assert response.context["form"].errors["attendees"]
        # The service refuses them too.
        with pytest.raises(ValidationError) as caught:
            services.create_session(
                supervisor,
                title="T",
                start=at(10),
                end=at(11),
                location="Room",
                attendees=[employee, person],
            )
        assert caught.value.message_dict["attendees"] == [
            "Choose only active members of your own team."
        ]
    assert not TrainingSession.objects.exists()


@pytest.mark.django_db
def test_a_duplicate_attendee_is_refused(supervisor, employee):
    with pytest.raises(ValidationError) as caught:
        services.create_session(
            supervisor,
            title="T",
            start=at(10),
            end=at(11),
            location="Room",
            attendees=[employee, employee],
        )
    assert caught.value.message_dict["attendees"] == [
        "Each employee can be added only once."
    ]

    session = make_session(supervisor, [employee], at(10), at(11))
    duplicate = SessionAttendee(session=session, employee=employee)
    with pytest.raises(ValidationError):
        duplicate.full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        duplicate.save()


# --- Times ----------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("end_time", ["10:00", "09:30"])
def test_the_end_must_be_after_the_start(client, supervisor, employee, end_time):
    client.force_login(supervisor)

    response = client.post(NEW, form_data(employee, end_time=end_time))

    assert response.context["form"].errors["end_time"] == [
        "The end time must be after the start time."
    ]
    assert not TrainingSession.objects.exists()


@pytest.mark.django_db
def test_the_end_after_start_rule_is_in_the_model_and_the_database(
    supervisor, employee
):
    session = TrainingSession(
        supervisor=supervisor, title="T", start=at(11), end=at(10), location="R"
    )
    with pytest.raises(ValidationError) as caught:
        session.full_clean()
    assert "end" in caught.value.message_dict

    saved = make_session(supervisor, [employee], at(10), at(11))
    with pytest.raises(IntegrityError), transaction.atomic():
        TrainingSession.objects.filter(pk=saved.pk).update(end=at(10))


@pytest.mark.django_db
def test_cancel_time_must_match_the_status_in_the_database(supervisor, employee):
    saved = make_session(supervisor, [employee], at(10), at(11))
    with pytest.raises(IntegrityError), transaction.atomic():
        TrainingSession.objects.filter(pk=saved.pk).update(
            status=TrainingSession.Status.CANCELLED
        )


@pytest.mark.django_db
def test_sessions_cant_be_scheduled_in_the_past(client, supervisor, employee):
    client.force_login(supervisor)
    yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()

    response = client.post(NEW, form_data(employee, date=yesterday))
    assert response.context["form"].errors["date"] == [
        "Sessions can't be scheduled in the past."
    ]

    # Today, but at a time that has already passed.
    earlier = timezone.localtime() - timedelta(minutes=5)
    if earlier.date() == timezone.localdate():
        response = client.post(
            NEW,
            form_data(
                employee,
                date=earlier.date().isoformat(),
                start_time=earlier.strftime("%H:%M"),
                end_time="23:59",
            ),
        )
        assert response.context["form"].errors["start_time"]

    with pytest.raises(ValidationError) as caught:
        services.create_session(
            supervisor,
            title="T",
            start=timezone.now() - timedelta(hours=2),
            end=timezone.now() - timedelta(hours=1),
            location="Room",
            attendees=[employee],
        )
    assert caught.value.message_dict["start"] == ["A session can't start in the past."]
    assert not TrainingSession.objects.exists()


@pytest.mark.django_db
def test_only_the_seed_can_create_past_sessions(supervisor, employee):
    start = timezone.now() - timedelta(days=2)

    session = services.create_session(
        supervisor,
        title="Earlier session",
        start=start,
        end=start + timedelta(hours=1),
        location="Room",
        attendees=[employee],
        allow_past=True,
    )

    assert session.has_ended


@pytest.mark.django_db
def test_times_are_entered_and_shown_in_central_time(client, supervisor, employee):
    client.force_login(supervisor)
    client.post(NEW, form_data(employee, start_time="14:30", end_time="15:45"))
    session = TrainingSession.objects.get()

    local = timezone.localtime(session.start)
    assert str(local.tzinfo) == "America/Chicago"
    assert (local.hour, local.minute) == (14, 30)
    html = client.get(reverse("scheduling:detail", args=[session.pk])).content.decode()
    assert "2:30 PM – 3:45 PM (Central)" in html


# --- Prefills -------------------------------------------------------------


@pytest.mark.django_db
def test_a_future_date_can_be_prefilled(client, supervisor):
    client.force_login(supervisor)

    response = client.get(NEW + f"?date={day(5).isoformat()}")

    assert response.context["form"].initial["date"] == day(5)
    assert f'value="{day(5).isoformat()}"' in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("value", ["yesterday", "not-a-date", "2026-02-30", ""])
def test_a_past_or_unreadable_date_is_not_prefilled(client, supervisor, value):
    client.force_login(supervisor)
    if value == "yesterday":
        value = (timezone.localdate() - timedelta(days=1)).isoformat()

    response = client.get(NEW + f"?date={value}")

    assert response.status_code == 200
    assert "date" not in response.context["form"].initial


@pytest.mark.django_db
def test_an_employee_can_be_prefilled(client, supervisor, other_supervisor, employee):
    outsider = make_user("outsider", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    client.force_login(supervisor)

    mine = client.get(NEW + f"?employee={employee.pk}").content.decode()
    theirs = client.get(NEW + f"?employee={outsider.pk}").content.decode()

    assert re.search(rf'value="{employee.pk}"[^>]*\bchecked\b', mine)
    # Someone outside the team isn't even offered.
    assert "outsider" not in theirs


# --- Linked course --------------------------------------------------------


@pytest.mark.django_db
def test_linking_a_course_never_completes_an_assignment(client, supervisor, employee):
    course = make_course(supervisor)
    assignment = make_assignment(employee, course, supervisor)
    client.force_login(supervisor)

    client.post(NEW, form_data(employee, course=course.pk))
    session = TrainingSession.objects.get()
    assert session.course == course
    session.attendees.update(attendance=SessionAttendee.Attendance.ATTENDED)

    assignment.refresh_from_db()
    assert assignment.completed_at is None


# --- Who may schedule -----------------------------------------------------


@pytest.mark.django_db
def test_employees_cannot_schedule(client, supervisor, employee):
    client.force_login(employee)

    assert client.get(NEW).status_code == 403
    assert client.post(NEW, form_data(employee)).status_code == 403
    with pytest.raises(PermissionDenied):
        services.create_session(
            employee,
            title="T",
            start=at(10),
            end=at(11),
            location="Room",
            attendees=[employee],
        )
    assert not TrainingSession.objects.exists()


@pytest.mark.django_db
def test_anonymous_users_are_sent_to_login(client):
    for url in (NEW, reverse("scheduling:list")):
        response = client.get(url)
        assert response.status_code == 302
        assert reverse("accounts:login") in response.url
