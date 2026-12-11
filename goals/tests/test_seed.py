from io import StringIO

import pytest
from django.core.management import call_command

from goals.models import Goal, GoalUpdate


def run_seed():
    out, err = StringIO(), StringIO()
    call_command("seed", stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


@pytest.mark.django_db
def test_seed_adds_goals_in_every_state():
    out, err = run_seed()

    goals = Goal.objects.with_latest_percent()
    assert "Development goals: 12 created" in out
    assert "goal" not in err
    assert goals.active().exclude(pk__in=Goal.objects.overdue()).exists()
    assert goals.overdue().count() == 2
    assert goals.filter(status=Goal.Status.COMPLETED).count() == 2
    assert goals.filter(status=Goal.Status.CANCELLED).count() == 2
    # Completed, then reopened: active again, with the history kept.
    reopened = goals.get(title="Document the receiving process")
    assert reopened.is_active and reopened.closed_at is None
    assert reopened.latest_percent == 90
    # Zero, a newer lower percent, a later text-only update, and none at all.
    expected = {
        "Handle escalations independently": 0,
        "Refresh ten help articles": 35,
        "Shorten call wrap-up time": 45,
        "Learn basic reporting queries": None,
    }
    for title, percent in expected.items():
        assert goals.get(title=title).latest_percent == percent
    for goal in goals:
        goal.full_clean()
        supervisor = goal.employee.profile.supervisor
        assert goal.created_by == supervisor
        for update in goal.updates.all():
            update.full_clean()
            assert update.author in (goal.employee, supervisor)
    # Both teams have goals, and both sides post updates.
    assert goals.values("created_by").distinct().count() == 2
    roles = GoalUpdate.objects.values_list("author__profile__role", flat=True)
    assert set(roles) == {"supervisor", "employee"}


@pytest.mark.django_db
def test_seed_twice_adds_nothing_and_keeps_changes():
    run_seed()
    changed = Goal.objects.get(title="Shorten call wrap-up time")
    Goal.objects.filter(pk=changed.pk).update(description="Edited by hand.")
    goals = list(Goal.objects.order_by("pk").values())
    updates = list(GoalUpdate.objects.order_by("pk").values())

    out, _ = run_seed()

    assert "Development goals: 0 created, 12 already present" in out
    assert list(Goal.objects.order_by("pk").values()) == goals
    assert list(GoalUpdate.objects.order_by("pk").values()) == updates
