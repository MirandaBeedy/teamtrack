import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import User, make_goal, make_user
from goals import services


def detail_url(goal):
    return reverse("goals:detail", args=[goal.pk])


def shown_actions(client, goal):
    text = client.get(detail_url(goal)).text
    names = ("add_update", "complete", "cancel", "reopen")
    return {n for n in names if reverse(f"goals:{n}", args=[goal.pk]) in text}


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["active", "completed", "cancelled"])
def test_actions_shown_match_the_role_and_status(client, supervisor, employee, status):
    goal = make_goal(employee, supervisor, status=status)
    active = status == "active"

    client.force_login(supervisor)
    assert shown_actions(client, goal) == (
        {"add_update", "complete", "cancel"} if active else {"reopen"}
    )
    client.force_login(employee)
    assert shown_actions(client, goal) == ({"add_update"} if active else set())


@pytest.mark.django_db
def test_history_shows_author_note_and_percent(client, supervisor, employee):
    User.objects.filter(pk=employee.pk).update(first_name="Avery", last_name="Stone")
    User.objects.filter(pk=supervisor.pk).update(first_name="Robin", last_name="Hale")
    goal = make_goal(employee, supervisor)
    services.add_update(goal, employee, text="First note.", percent=0)
    services.add_update(goal, supervisor, text="Second note.")
    client.force_login(employee)

    response = client.get(detail_url(goal))

    # Newest first, with each update's own author.
    assert [
        (u.author.get_full_name(), u.text) for u in response.context["updates"]
    ] == [
        ("Robin Hale", "Second note."),
        ("Avery Stone", "First note."),
    ]
    history = response.text.split("Progress updates</h2>")[1]
    assert "Robin Hale, " in history and "Avery Stone, " in history
    assert "(Central)" in history
    assert ">0%</span>" in history  # zero is shown, not treated as missing


@pytest.mark.django_db
def test_a_goal_outside_the_users_scope_returns_404(
    client, supervisor, other_supervisor, employee
):
    goal = make_goal(employee, supervisor)
    coworker = make_user("emp-coworker", Profile.Role.EMPLOYEE, supervisor=supervisor)

    for outsider in (other_supervisor, coworker):
        client.force_login(outsider)
        assert client.get(detail_url(goal)).status_code == 404


@pytest.mark.django_db
def test_after_a_transfer_the_goal_moves_and_updates_stay_attributed(
    client, supervisor, other_supervisor, employee
):
    goal = make_goal(employee, supervisor)
    services.add_update(goal, supervisor, text="From the first supervisor.")
    employee.profile.supervisor = other_supervisor
    employee.profile.full_clean()
    employee.profile.save()

    client.force_login(supervisor)
    assert client.get(detail_url(goal)).status_code == 404

    client.force_login(other_supervisor)
    client.post(
        reverse("goals:add_update", args=[goal.pk]), {"text": "From the new one."}
    )
    updates = client.get(detail_url(goal)).context["updates"]
    assert [u.author for u in updates] == [other_supervisor, supervisor]
    goal.refresh_from_db()
    assert goal.created_by == supervisor


@pytest.mark.django_db
def test_every_goal_page_requires_a_valid_profile(client, supervisor, employee):
    goal = make_goal(employee, supervisor)
    client.force_login(User.objects.create_user(username="no-profile", password="x"))

    for name in ("detail", "add_update"):
        assert client.get(reverse(f"goals:{name}", args=[goal.pk])).status_code == 403
    for name in ("complete", "cancel", "reopen"):
        assert client.post(reverse(f"goals:{name}", args=[goal.pk])).status_code == 403
    for name in ("list", "new"):
        assert client.get(reverse(f"goals:{name}")).status_code == 403
