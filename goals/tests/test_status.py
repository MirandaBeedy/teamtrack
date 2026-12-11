from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_goal, make_user
from goals import services
from goals.models import Goal, GoalUpdate

ACTIONS = ["complete", "cancel", "reopen"]
SERVICES = {
    "complete": services.complete_goal,
    "cancel": services.cancel_goal,
    "reopen": services.reopen_goal,
}


def action_url(action, goal):
    return reverse(f"goals:{action}", args=[goal.pk])


def snapshot(goal):
    """Every stored value of the goal and its progress history."""
    return (
        Goal.objects.values().get(pk=goal.pk),
        list(GoalUpdate.objects.filter(goal=goal).values()),
    )


def transfer(employee, new_supervisor):
    employee.profile.supervisor = new_supervisor
    employee.profile.full_clean()
    employee.profile.save()


@pytest.fixture
def goal_with_history(supervisor, employee):
    """An active goal with progress from both people."""
    goal = make_goal(employee, supervisor, success_criteria="Two good huddles.")
    services.add_update(goal, employee, text="Drafted the agenda.", percent=30)
    services.add_update(goal, supervisor, text="Good start.")
    return goal


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("action", "before", "after"),
    [
        ("complete", "active", "completed"),
        ("cancel", "active", "cancelled"),
        ("reopen", "completed", "active"),
        ("reopen", "cancelled", "active"),
    ],
)
def test_only_the_supervisor_can_change_a_goals_status(
    client, supervisor, employee, action, before, after
):
    goal = make_goal(employee, supervisor, status=before)
    original = Goal.objects.values().get(pk=goal.pk)
    url = reverse(f"goals:{action}", args=[goal.pk])

    # The employee can see this goal, but every status action is refused.
    client.force_login(employee)
    assert client.get(reverse("goals:detail", args=[goal.pk])).status_code == 200
    assert client.post(url).status_code == 403
    assert Goal.objects.values().get(pk=goal.pk) == original

    # The same request from their current supervisor changes the status.
    client.force_login(supervisor)
    assert client.post(url).status_code == 302
    goal.refresh_from_db()
    assert goal.status == after


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("action", "status"),
    [
        ("complete", "completed"),
        ("complete", "cancelled"),
        ("cancel", "completed"),
        ("cancel", "cancelled"),
        ("reopen", "active"),
    ],
)
def test_invalid_status_changes_are_refused_and_change_nothing(
    client, supervisor, goal_with_history, action, status
):
    goal = goal_with_history
    if status != "active":
        Goal.objects.filter(pk=goal.pk).update(status=status, closed_at=timezone.now())
    before = snapshot(goal)
    client.force_login(supervisor)

    assert client.post(action_url(action, goal)).status_code == 403
    assert snapshot(goal) == before


@pytest.mark.django_db
@pytest.mark.parametrize("action", ACTIONS)
def test_status_changes_refused_for_the_employee_keep_the_history(
    client, employee, supervisor, goal_with_history, action
):
    goal = goal_with_history
    if action == "reopen":
        services.complete_goal(goal, supervisor)
    before = snapshot(goal)
    client.force_login(employee)

    assert client.post(action_url(action, goal)).status_code == 403
    assert snapshot(goal) == before


@pytest.mark.django_db
@pytest.mark.parametrize("action", ACTIONS)
def test_status_changes_require_post(client, supervisor, goal_with_history, action):
    before = snapshot(goal_with_history)
    client.force_login(supervisor)

    assert client.get(action_url(action, goal_with_history)).status_code == 405
    assert snapshot(goal_with_history) == before


@pytest.mark.django_db
@pytest.mark.parametrize("action", ACTIONS)
def test_people_outside_the_goals_scope_get_404(
    client, supervisor, other_supervisor, goal_with_history, action
):
    coworker = make_user("emp-coworker", Profile.Role.EMPLOYEE, supervisor=supervisor)
    before = snapshot(goal_with_history)

    for outsider in (other_supervisor, coworker):
        client.force_login(outsider)
        assert client.post(action_url(action, goal_with_history)).status_code == 404
    assert snapshot(goal_with_history) == before


@pytest.mark.django_db
@pytest.mark.parametrize("action", ["complete", "cancel"])
def test_closing_records_when_and_reopening_restores_the_goal(
    client, supervisor, goal_with_history, action
):
    goal = goal_with_history
    goal_before, updates_before = snapshot(goal)
    client.force_login(supervisor)

    started = timezone.now()
    client.post(action_url(action, goal))
    goal.refresh_from_db()
    assert started <= goal.closed_at <= timezone.now()

    client.post(action_url("reopen", goal))
    goal_after, updates_after = snapshot(goal)
    assert goal_after["closed_at"] is None
    # Apart from the last-modified time, the goal is exactly as it was.
    goal_before.pop("updated_at")
    goal_after.pop("updated_at")
    assert goal_after == goal_before
    assert updates_after == updates_before


@pytest.mark.django_db
def test_a_reopened_goal_with_a_past_target_date_is_overdue(
    client, supervisor, employee
):
    past = timezone.localdate() - timedelta(days=5)
    goal = make_goal(employee, supervisor, status="completed", target_date=past)
    assert not goal.is_overdue
    assert not Goal.objects.overdue().exists()
    client.force_login(supervisor)

    client.post(action_url("reopen", goal))

    goal.refresh_from_db()
    assert goal.target_date == past
    assert goal.is_overdue
    assert list(Goal.objects.overdue()) == [goal]


@pytest.mark.django_db
def test_a_goal_due_today_is_not_overdue(supervisor, employee):
    goal = make_goal(employee, supervisor, target_date=timezone.localdate())

    assert not goal.is_overdue
    assert not Goal.objects.overdue().exists()


@pytest.mark.django_db
def test_authority_follows_the_current_supervisor_after_a_transfer(
    client, supervisor, other_supervisor, employee, goal_with_history
):
    goal = goal_with_history
    _, updates_before = snapshot(goal)
    transfer(employee, other_supervisor)

    client.force_login(supervisor)  # the previous supervisor and goal creator
    for action in ACTIONS:
        assert client.post(action_url(action, goal)).status_code == 404

    client.force_login(other_supervisor)
    assert client.post(action_url("complete", goal)).status_code == 302
    assert client.post(action_url("reopen", goal)).status_code == 302
    assert client.post(action_url("cancel", goal)).status_code == 302

    goal_after, updates_after = snapshot(goal)
    assert goal_after["status"] == "cancelled"
    assert goal_after["created_by_id"] == supervisor.pk
    assert updates_after == updates_before


@pytest.mark.django_db
@pytest.mark.parametrize("action", ACTIONS)
def test_the_service_refuses_a_supervisor_who_lost_the_employee(
    supervisor, other_supervisor, employee, goal_with_history, action
):
    """A transfer that lands between the page's check and the save is caught."""
    goal = goal_with_history
    if action == "reopen":
        services.complete_goal(goal, supervisor)
    transfer(employee, other_supervisor)
    before = snapshot(goal)

    with pytest.raises(PermissionDenied):
        SERVICES[action](goal, supervisor)
    with pytest.raises(PermissionDenied):
        services.add_update(goal, supervisor, text="Not my team now.")
    assert snapshot(goal) == before


@pytest.mark.django_db
def test_the_service_uses_the_current_status_not_a_stale_copy(
    supervisor, goal_with_history
):
    stale = goal_with_history
    services.complete_goal(stale, supervisor)
    before = snapshot(stale)
    assert stale.is_active  # this copy still says active

    with pytest.raises(services.GoalActionRefused):
        services.cancel_goal(stale, supervisor)
    assert snapshot(stale) == before
