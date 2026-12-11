from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from conftest import make_goal
from goals import services
from goals.models import Goal, GoalUpdate


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("posted", "shown"),
    [
        pytest.param(["", ""], "No percent reported yet", id="no-percent-yet"),
        pytest.param(["60", "35"], "Latest progress: 35%", id="newer-lower"),
        pytest.param(["60", "0"], "Latest progress: 0%", id="newer-zero"),
        pytest.param(["40", "", ""], "Latest progress: 40%", id="then-text-only"),
        pytest.param(["60", "35", ""], "Latest progress: 35%", id="lower-then-text"),
        pytest.param(["60", "0", ""], "Latest progress: 0%", id="zero-then-text"),
    ],
)
def test_a_goal_shows_its_latest_reported_percent(
    client, supervisor, employee, posted, shown
):
    goal = make_goal(employee, supervisor)
    client.force_login(employee)
    for percent in posted:
        response = client.post(
            reverse("goals:add_update", args=[goal.pk]),
            {"text": "Progress note.", "percent": percent},
        )
        assert response.status_code == 302

    response = client.get(reverse("goals:detail", args=[goal.pk]))

    assert shown in response.content.decode()


@pytest.mark.django_db
def test_updates_with_the_same_timestamp_are_ordered_by_pk(supervisor, employee):
    goal = make_goal(employee, supervisor)
    for percent in (70, 20, None):
        services.add_update(goal, employee, text="Note.", percent=percent)
    GoalUpdate.objects.update(created_at=timezone.now())

    assert Goal.objects.with_latest_percent().get().latest_percent == 20
    assert [u.percent for u in goal.updates.all()] == [None, 20, 70]


@pytest.mark.django_db
def test_the_newest_timestamp_wins_over_the_highest_pk(supervisor, employee):
    goal = make_goal(employee, supervisor)
    newest = services.add_update(goal, employee, percent=15)
    services.add_update(goal, employee, percent=80)
    GoalUpdate.objects.filter(pk=newest.pk).update(
        created_at=timezone.now() + timedelta(minutes=5)
    )

    assert Goal.objects.with_latest_percent().get().latest_percent == 15


@pytest.mark.django_db
def test_each_goal_gets_its_own_latest_percent(supervisor, employee):
    first = make_goal(employee, supervisor)
    second = make_goal(employee, supervisor)
    services.add_update(first, employee, percent=30)
    services.add_update(second, employee, percent=90)

    goals = Goal.objects.with_latest_percent()
    assert goals.get(pk=first.pk).latest_percent == 30
    assert goals.get(pk=second.pk).latest_percent == 90


def test_the_latest_percent_is_not_a_stored_field():
    names = {field.name for field in Goal._meta.get_fields()}
    assert not {"latest_percent", "percent"} & names
