"""Employee dashboard: Action Needed, upcoming sessions and active goals."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from coaching.models import CoachingRecord
from conftest import (
    make_assignment,
    make_coaching_record,
    make_course,
    make_goal,
    make_session,
    make_user,
)
from goals.models import GoalUpdate
from scheduling.models import SessionAttendee

HOME = reverse("dashboard:home")


@pytest.mark.django_db
def test_action_needed_lists_coaching_and_open_training_by_due_date(
    client, supervisor, employee
):
    today = timezone.localdate()
    to_ack = make_coaching_record(
        employee, supervisor, status=CoachingRecord.Status.SHARED
    )
    make_coaching_record(employee, supervisor, acknowledged=True)
    make_coaching_record(employee, supervisor)  # draft, never shown
    for title, due, done in [
        ("Later", today + timedelta(days=10), False),
        ("Overdue", today - timedelta(days=2), False),
        ("Soon", today + timedelta(days=1), False),
        ("Finished", today, True),
    ]:
        make_assignment(
            employee,
            make_course(supervisor, title=title),
            supervisor,
            due_date=due,
            completed_at=timezone.now() if done else None,
        )
    client.force_login(employee)

    response = client.get(HOME)
    home = response.context["home"]

    assert [r.pk for r in home.to_acknowledge] == [to_ack.pk]
    assert [(a.course.title, a.is_overdue) for a in home.open_training] == [
        ("Overdue", True),
        ("Soon", False),
        ("Later", False),
    ]
    assert response.text.count("data-overdue") == 1


@pytest.mark.django_db
def test_upcoming_sessions_hide_other_attendees_attendance(
    client, supervisor, employee
):
    colleague = make_user("emp-colleague", Profile.Role.EMPLOYEE, supervisor=supervisor)
    now = timezone.now()
    upcoming = make_session(
        supervisor,
        [employee, colleague],
        now + timedelta(days=1),
        now + timedelta(days=1, hours=1),
        title="Group practice",
    )
    SessionAttendee.objects.filter(session=upcoming, employee=colleague).update(
        attendance=SessionAttendee.Attendance.EXCUSED
    )
    make_session(
        supervisor,
        [employee],
        now + timedelta(days=2),
        now + timedelta(days=2, hours=1),
        title="Called off",
        status="cancelled",
    )
    make_session(
        supervisor,
        [employee],
        now - timedelta(days=1),
        now - timedelta(days=1) + timedelta(hours=1),
        title="Last week",
    )
    client.force_login(employee)

    response = client.get(HOME)

    assert [s.title for s in response.context["home"].upcoming_sessions] == [
        "Group practice"
    ]
    assert "Excused" not in response.text


@pytest.mark.django_db
def test_active_goals_show_latest_percent_and_target_date(client, supervisor, employee):
    goal = make_goal(employee, supervisor, title="Lead a huddle")
    GoalUpdate.objects.create(goal=goal, author=employee, percent=40)
    make_goal(employee, supervisor, title="Closed goal", status="completed")
    client.force_login(employee)

    response = client.get(HOME)

    assert [g.title for g in response.context["home"].active_goals] == ["Lead a huddle"]
    assert "Latest progress: 40%" in response.text
    target = goal.target_date
    assert f"Target {target:%b} {target.day}, {target.year}" in response.text


@pytest.mark.django_db
def test_employee_counts_match_their_linked_lists(client, supervisor, employee):
    now = timezone.now()
    make_coaching_record(employee, supervisor, status=CoachingRecord.Status.SHARED)
    make_assignment(
        employee, make_course(supervisor), supervisor, due_date=timezone.localdate()
    )
    make_goal(employee, supervisor)
    make_session(
        supervisor,
        [employee],
        now + timedelta(days=1),
        now + timedelta(days=1, hours=1),
    )
    client.force_login(employee)
    home = client.get(HOME).context["home"]

    links = {
        "to_acknowledge": f"{reverse('coaching:list')}?status=awaiting",
        "open_training": reverse("training:assignment_list"),
        "upcoming_sessions": reverse("scheduling:list"),
        "active_goals": reverse("goals:list"),
    }

    assert {
        key: (len(getattr(home, key)), client.get(url).context["paginator"].count)
        for key, url in links.items()
    } == {key: (1, 1) for key in links}
