"""This Week: today through today + 6 (DUE_SOON_DAYS), nothing overdue."""

from datetime import datetime, time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import (
    make_assignment,
    make_course,
    make_goal,
    make_session,
    make_user,
)

HOME = reverse("dashboard:home")


def day(n):
    return timezone.localdate() + timedelta(days=n)


def central(on, hour, minute=0):
    return timezone.make_aware(datetime.combine(on, time(hour, minute)))


@pytest.mark.django_db
def test_this_week_covers_today_through_day_six(client, supervisor, employee):
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    now = timezone.now()

    # Sessions: not ended, not cancelled, starting before day 7.
    make_session(
        supervisor,
        [employee],
        now - timedelta(hours=3),
        now - timedelta(hours=2),
        title="Already ended",
    )
    make_session(
        supervisor,
        [employee],
        central(day(1), 12),
        central(day(1), 13),
        title="Tomorrow",
    )
    make_session(
        supervisor,
        [employee],
        central(day(2), 9),
        central(day(2), 10),
        title="Called off",
        status="cancelled",
    )
    make_session(
        supervisor,
        [employee],
        central(day(6), 23),
        central(day(6), 23, 30),
        title="Day 6 late",
    )
    make_session(
        supervisor,
        [employee],
        central(day(7), 0, 30),
        central(day(7), 1),
        title="Day 7",
    )

    # Training: open, due today through day 6, active employees only.
    for title, due, person, done in [
        ("Due yesterday", day(-1), employee, False),
        ("Due today", day(0), employee, False),
        ("Done already", day(2), employee, True),
        ("Due day 6", day(6), employee, False),
        ("Due day 7", day(7), employee, False),
        ("Departed's", day(1), departed, False),
    ]:
        make_assignment(
            person,
            make_course(supervisor, title=title),
            supervisor,
            due_date=due,
            completed_at=now if done else None,
        )

    # Goals: active, target today through day 6, active employees only.
    for title, target, person, status in [
        ("Past target", day(-1), employee, "active"),
        ("Target today", day(0), employee, "active"),
        ("Completed", day(2), employee, "completed"),
        ("Target day 6", day(6), employee, "active"),
        ("Target day 7", day(7), employee, "active"),
        ("Departed goal", day(1), departed, "active"),
    ]:
        make_goal(person, supervisor, title=title, target_date=target, status=status)

    departed.is_active = False
    departed.save()
    client.force_login(supervisor)

    week = client.get(HOME).context["this_week"]

    assert {
        "sessions": [s.title for s in week.sessions],
        "training": [a.course.title for a in week.training],
        "goals": [g.title for g in week.goals],
    } == {
        "sessions": ["Tomorrow", "Day 6 late"],
        "training": ["Due today", "Due day 6"],
        "goals": ["Target today", "Target day 6"],
    }
