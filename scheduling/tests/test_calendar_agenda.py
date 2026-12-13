"""Agenda: 14 days from the selected start date, and busy days."""

from datetime import datetime, time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from conftest import make_session

AGENDA = reverse("calendar:agenda")


def central(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def book(supervisor, employee, day, hour, minute=0, **fields):
    """A one-hour (or shorter, late-evening) session at a Central time."""
    start = central(day, hour, minute)
    end = min(start + timedelta(hours=1), central(day, 23, 59))
    return make_session(supervisor, [employee], start, end, **fields)


@pytest.mark.django_db
def test_the_agenda_shows_the_start_date_and_the_next_13_days(
    client, supervisor, employee
):
    start = timezone.localdate() + timedelta(days=10)
    book(supervisor, employee, start - timedelta(days=1), 12, title="Day before")
    book(supervisor, employee, start, 9, title="First day")
    # 11:30 PM Central is already the next day in UTC: still the 14th day.
    book(supervisor, employee, start + timedelta(days=13), 23, 30, title="Last day")
    book(supervisor, employee, start + timedelta(days=14), 0, 30, title="Day 15")
    client.force_login(supervisor)

    response = client.get(AGENDA, {"start": start.isoformat()})

    days = response.context["days"]
    assert [day.date for day in days] == [start + timedelta(days=n) for n in range(14)]
    assert [s.title for s in days[0].sessions] == ["First day"]
    assert [s.title for s in days[13].sessions] == ["Last day"]
    assert all(not day.sessions for day in days[1:13])


@pytest.mark.django_db
def test_the_agenda_starts_today_by_default(client, supervisor):
    client.force_login(supervisor)

    days = client.get(AGENDA).context["days"]

    today = timezone.localdate()
    assert [day.date for day in days] == [today + timedelta(days=n) for n in range(14)]


@pytest.mark.django_db
def test_a_day_is_busy_with_three_active_sessions_and_cancelled_ones_do_not_count(
    client, supervisor, employee
):
    busy = timezone.localdate() + timedelta(days=3)
    quiet = busy + timedelta(days=1)
    for hour in (9, 11, 13):
        book(supervisor, employee, busy, hour)
    book(supervisor, employee, quiet, 9)
    book(supervisor, employee, quiet, 11)
    book(supervisor, employee, quiet, 13, status="cancelled")
    client.force_login(supervisor)

    # Busy is about workload, so Show cancelled doesn't change it.
    for query in ({}, {"cancelled": "1"}):
        days = client.get(AGENDA, query).context["days"]
        dated = [day.date for day in days]
        assert busy in dated and quiet in dated
        assert [day.date for day in days if day.is_busy] == [busy]
