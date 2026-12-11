import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_goal, make_user
from goals import services
from goals import urls as goal_urls
from goals.models import Goal, GoalUpdate


@pytest.mark.django_db
@pytest.mark.parametrize("poster", ["employee", "supervisor"])
@pytest.mark.parametrize(
    ("status", "expected_code", "expected_updates"),
    [("active", 302, 1), ("completed", 403, 0), ("cancelled", 403, 0)],
)
def test_progress_can_be_posted_only_while_the_goal_is_active(
    client, supervisor, employee, poster, status, expected_code, expected_updates
):
    goal = make_goal(employee, supervisor, status=status)
    client.force_login({"employee": employee, "supervisor": supervisor}[poster])

    response = client.post(
        reverse("goals:add_update", args=[goal.pk]),
        {"text": "Ran the first huddle.", "percent": "40"},
    )

    assert response.status_code == expected_code
    assert GoalUpdate.objects.filter(goal=goal).count() == expected_updates


def add_url(goal):
    return reverse("goals:add_update", args=[goal.pk])


@pytest.mark.django_db
@pytest.mark.parametrize("poster", ["employee", "supervisor"])
@pytest.mark.parametrize("status", ["completed", "cancelled"])
def test_a_closed_goal_refuses_get_and_post_and_stays_unchanged(
    client, supervisor, employee, poster, status
):
    goal = make_goal(employee, supervisor)
    services.add_update(goal, employee, text="Earlier progress.", percent=20)
    Goal.objects.filter(pk=goal.pk).update(status=status, closed_at=timezone.now())
    goal_before = Goal.objects.values().get(pk=goal.pk)
    updates_before = list(GoalUpdate.objects.values())
    client.force_login({"employee": employee, "supervisor": supervisor}[poster])

    assert client.get(add_url(goal)).status_code == 403
    assert client.post(add_url(goal), {"text": "More."}).status_code == 403

    assert Goal.objects.values().get(pk=goal.pk) == goal_before
    assert list(GoalUpdate.objects.values()) == updates_before


@pytest.mark.django_db
def test_a_goal_closed_after_the_form_was_opened_refuses_the_update(
    supervisor, employee
):
    stale = make_goal(employee, supervisor)
    Goal.objects.filter(pk=stale.pk).update(
        status=Goal.Status.COMPLETED, closed_at=timezone.now()
    )
    assert stale.is_active  # the caller still holds the old status

    with pytest.raises(services.GoalActionRefused):
        services.add_update(stale, employee, text="Too late.")
    assert not GoalUpdate.objects.exists()


@pytest.mark.django_db
def test_people_outside_the_goals_scope_cannot_post_and_get_404(
    client, supervisor, other_supervisor, employee
):
    goal = make_goal(employee, supervisor)
    coworker = make_user("emp-coworker", Profile.Role.EMPLOYEE, supervisor=supervisor)

    for outsider in (other_supervisor, coworker):
        client.force_login(outsider)
        assert client.get(add_url(goal)).status_code == 404
        assert client.post(add_url(goal), {"text": "Hello."}).status_code == 404
    assert not GoalUpdate.objects.exists()


@pytest.mark.django_db
def test_anonymous_users_are_sent_to_login(client, supervisor, employee):
    goal = make_goal(employee, supervisor)

    response = client.post(add_url(goal), {"text": "Hello."})

    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))
    assert not GoalUpdate.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("text", "percent", "stored"),
    [
        ("Note and percent.", "40", ("Note and percent.", 40)),
        ("Note only.", "", ("Note only.", None)),
        ("", "40", ("", 40)),
        ("", "0", ("", 0)),
        ("  ", "100", ("", 100)),
    ],
)
def test_an_update_holds_a_note_a_percent_or_both(
    client, supervisor, employee, text, percent, stored
):
    goal = make_goal(employee, supervisor)
    client.force_login(employee)

    response = client.post(add_url(goal), {"text": text, "percent": percent})

    assert response.status_code == 302
    update = GoalUpdate.objects.get()
    assert (update.text, update.percent) == stored
    assert (update.goal, update.author) == (goal, employee)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("text", "percent", "message"),
    [
        ("", "", "Enter a progress note, a percent complete, or both."),
        ("   ", "", "Enter a progress note, a percent complete, or both."),
        ("Note.", "-1", "greater than or equal to 0"),
        ("Note.", "101", "less than or equal to 100"),
        ("Note.", "12.5", "Enter a whole number."),
        ("Note.", "half", "Enter a whole number."),
    ],
)
def test_an_invalid_update_is_refused_with_a_message(
    client, supervisor, employee, text, percent, message
):
    goal = make_goal(employee, supervisor)
    client.force_login(employee)

    response = client.post(add_url(goal), {"text": text, "percent": percent})

    assert response.status_code == 200
    assert message in response.text
    assert not GoalUpdate.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("percent", [-1, 101])
def test_percent_range_is_enforced_by_validation_and_the_database(
    supervisor, employee, percent
):
    goal = make_goal(employee, supervisor)

    with pytest.raises(ValidationError) as caught:
        services.add_update(goal, employee, text="Note.", percent=percent)
    assert "percent" in caught.value.message_dict
    with pytest.raises(IntegrityError), transaction.atomic():
        GoalUpdate.objects.create(goal=goal, author=employee, percent=percent)
    assert not GoalUpdate.objects.exists()


@pytest.mark.django_db
def test_reporting_100_percent_does_not_complete_the_goal(client, supervisor, employee):
    goal = make_goal(employee, supervisor)
    client.force_login(employee)

    client.post(add_url(goal), {"percent": "100"})

    goal.refresh_from_db()
    assert goal.is_active
    assert goal.closed_at is None


@pytest.mark.django_db
def test_posting_never_changes_earlier_updates(client, supervisor, employee):
    goal = make_goal(employee, supervisor)
    services.add_update(goal, employee, text="First.", percent=10)
    before = GoalUpdate.objects.values().get()
    client.force_login(supervisor)

    # A crafted author, goal or timestamp in the POST is ignored.
    client.post(
        add_url(goal),
        {
            "text": "Second.",
            "author": employee.pk,
            "id": before["id"],
            "created_at": "2020-01-01",
        },
    )

    assert GoalUpdate.objects.values().get(pk=before["id"]) == before
    newest = GoalUpdate.objects.first()
    assert (newest.text, newest.author) == ("Second.", supervisor)
    assert newest.created_at >= before["created_at"]


def test_there_are_no_routes_to_edit_or_delete_goals_or_updates():
    assert {pattern.name for pattern in goal_urls.urlpatterns} == {
        "list",
        "new",
        "detail",
        "add_update",
        "complete",
        "cancel",
        "reopen",
    }
