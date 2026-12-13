"""Agenda statistics: the next seven days, today through today + 6."""

from datetime import datetime, time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user

AGENDA = reverse("calendar:agenda")


def central(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def book(supervisor, attendees, day, hour, minute=0, **fields):
    start = central(day, hour, minute)
    end = start + timedelta(minutes=25)
    return make_session(supervisor, attendees, start, end, **fields)


@pytest.mark.django_db
def test_stats_count_today_through_day_six_and_ignore_the_agenda_filters(
    client, supervisor, employee
):
    second = make_user("emp-second", Profile.Role.EMPLOYEE, supervisor=supervisor)
    today = timezone.localdate()
    day = lambda n: today + timedelta(days=n)  # noqa: E731

    book(supervisor, [employee], day(-1), 23, 30, title="Yesterday")
    book(supervisor, [employee, second], day(0), 0, 10, title="Today group")
    book(supervisor, [employee], day(2), 9, status="cancelled", title="Called off")
    book(supervisor, [employee], day(3), 9, title="Day 3 first")
    book(supervisor, [second], day(3), 11, title="Day 3 second")
    book(supervisor, [employee], day(6), 23, 30, title="Day 6 late")
    book(supervisor, [employee, second], day(7), 0, 10, title="Day 7")
    client.force_login(supervisor)

    # A different start date, the type filter and Show cancelled don't change
    # the statistics: they always describe the coming week.
    for query in (
        {},
        {"start": day(20).isoformat(), "type": "group", "cancelled": "1"},
    ):
        stats = client.get(AGENDA, query).context["stats"]

        assert (stats.active, stats.group, stats.individual, stats.cancelled) == (
            4,
            1,
            3,
            1,
        )
        assert (stats.busiest_day, stats.busiest_count) == (day(3), 2)


@pytest.mark.django_db
def test_a_quiet_week_has_no_busiest_day(client, supervisor, employee):
    book(
        supervisor,
        [employee],
        timezone.localdate() + timedelta(days=1),
        9,
        status="cancelled",
    )
    client.force_login(supervisor)

    stats = client.get(AGENDA).context["stats"]

    assert (stats.active, stats.cancelled) == (0, 1)
    assert stats.busiest_day is None
