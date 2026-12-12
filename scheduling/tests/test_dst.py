"""Central time and daylight saving time.

Dates are the next real transitions in America/Chicago (second Sunday of
March, first Sunday of November), so the tests keep working in later years.
"""

from datetime import date, time, timedelta

import pytest
from django import forms
from django.urls import reverse
from django.utils import timezone

from scheduling.forms import local_datetime
from scheduling.models import TrainingSession


def nth_sunday(year, month, n):
    first = date(year, month, 1)
    first_sunday = first + timedelta(days=(6 - first.weekday()) % 7)
    return first_sunday + timedelta(weeks=n - 1)


def next_transition(month, n):
    today = timezone.localdate()
    for year in (today.year, today.year + 1):
        candidate = nth_sunday(year, month, n)
        if candidate > today:
            return candidate
    raise AssertionError("unreachable")


SPRING = next_transition(3, 2)  # 2:00 AM jumps to 3:00 AM
FALL = next_transition(11, 1)  # 1:00-1:59 AM happens twice


def test_an_ordinary_time_is_read_as_central():
    value = local_datetime(SPRING - timedelta(days=1), time(9, 30))

    assert str(value.tzinfo) == "America/Chicago"
    assert (value.hour, value.minute) == (9, 30)


def test_a_time_skipped_by_spring_forward_is_refused():
    with pytest.raises(forms.ValidationError) as caught:
        local_datetime(SPRING, time(2, 30))

    assert "doesn't exist" in caught.value.messages[0]


def test_a_time_repeated_by_fall_back_is_refused():
    with pytest.raises(forms.ValidationError) as caught:
        local_datetime(FALL, time(1, 30))

    assert "happens twice" in caught.value.messages[0]


def test_times_just_outside_the_transitions_are_fine():
    assert local_datetime(SPRING, time(3, 0)).utcoffset() == timedelta(hours=-5)
    assert local_datetime(SPRING, time(1, 59)).utcoffset() == timedelta(hours=-6)
    assert local_datetime(FALL, time(2, 0)).utcoffset() == timedelta(hours=-6)
    assert local_datetime(FALL, time(0, 59)).utcoffset() == timedelta(hours=-5)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("day", "start", "end", "field"),
    [
        (SPRING, "02:15", "04:00", "start_time"),
        (SPRING, "01:00", "02:30", "end_time"),
        (FALL, "01:15", "03:00", "start_time"),
    ],
)
def test_the_form_refuses_ambiguous_or_missing_times(
    client, supervisor, employee, day, start, end, field
):
    client.force_login(supervisor)

    response = client.post(
        reverse("scheduling:new"),
        {
            "title": "Overnight drill",
            "date": day.isoformat(),
            "start_time": start,
            "end_time": end,
            "location": "Dock 4",
            "attendees": [employee.pk],
        },
    )

    assert response.status_code == 200
    assert response.context["form"].errors[field]
    assert not TrainingSession.objects.exists()


@pytest.mark.django_db
def test_a_session_across_the_spring_change_keeps_its_real_length(
    client, supervisor, employee
):
    client.force_login(supervisor)

    client.post(
        reverse("scheduling:new"),
        {
            "title": "Overnight drill",
            "date": SPRING.isoformat(),
            "start_time": "01:00",
            "end_time": "04:00",
            "location": "Dock 4",
            "attendees": [employee.pk],
        },
    )

    session = TrainingSession.objects.get()
    # Three hours on the clock, two hours of real time.
    assert session.end - session.start == timedelta(hours=2)
