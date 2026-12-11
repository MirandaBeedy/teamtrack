from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_goal, make_user
from goals import services

URL = reverse("goals:list")
TODAY = timezone.localdate()


@pytest.fixture
def data(supervisor, other_supervisor, employee):
    """Goals in every state on one team, plus one on another team."""
    teammate = make_user("emp-beta", Profile.Role.EMPLOYEE, supervisor=supervisor)
    outsider = make_user(
        "emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor
    )
    past = TODAY - timedelta(days=1)
    return {
        "teammate": teammate,
        "active": make_goal(employee, supervisor, title="Active goal"),
        "due_today": make_goal(teammate, supervisor, target_date=TODAY),
        "overdue": make_goal(employee, supervisor, target_date=past),
        "completed": make_goal(
            teammate, supervisor, status="completed", target_date=past
        ),
        "cancelled": make_goal(
            employee, supervisor, status="cancelled", target_date=past
        ),
        "outsider": make_goal(outsider, other_supervisor),
    }


TEAM = ("active", "due_today", "overdue", "completed", "cancelled")


def listed(client, query=""):
    return {goal.pk for goal in client.get(f"{URL}?{query}").context["goals"]}


def pks(data, *names):
    return {data[name].pk for name in names}


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ("active", "due_today", "overdue")),
        ("status=active", ("active", "due_today", "overdue")),
        ("status=overdue", ("overdue",)),
        ("status=completed", ("completed",)),
        ("status=cancelled", ("cancelled",)),
        ("status=all", TEAM),
        ("status=bogus", ("active", "due_today", "overdue")),
    ],
)
def test_status_filter_on_the_supervisors_team(
    client, supervisor, data, query, expected
):
    client.force_login(supervisor)

    assert listed(client, query) == pks(data, *expected)


@pytest.mark.django_db
def test_an_employee_sees_only_their_own_goals(client, employee, data):
    client.force_login(employee)

    assert listed(client, "status=all") == pks(data, "active", "overdue", "cancelled")
    assert listed(client, f"status=all&employee={data['teammate'].pk}") == set()


@pytest.mark.django_db
def test_employee_filter(client, supervisor, other_supervisor, data):
    query = f"status=all&employee={data['teammate'].pk}"

    client.force_login(supervisor)
    assert listed(client, query) == pks(data, "due_today", "completed")
    assert listed(client, "status=all&employee=²") == pks(data, *TEAM)

    client.force_login(other_supervisor)
    assert listed(client, query) == set()


@pytest.mark.django_db
def test_deactivated_employees_are_listed_only_on_request(
    client, supervisor, employee, data
):
    employee.is_active = False
    employee.save()
    client.force_login(supervisor)

    assert listed(client, "status=all") == pks(data, "due_today", "completed")
    assert listed(client, "status=all&inactive=1") == pks(data, *TEAM)


@pytest.mark.django_db
def test_overdue_is_labeled_with_text(client, employee, data):
    client.force_login(employee)

    text = client.get(f"{URL}?status=overdue").text

    assert "Overdue</span>" in text


@pytest.mark.django_db
def test_list_tab_and_detail_show_the_same_progress(client, supervisor, employee, data):
    goal = data["active"]
    services.add_update(goal, employee, percent=60)
    services.add_update(goal, employee, percent=35)
    services.add_update(goal, supervisor, text="Text only.")
    tab = reverse("employees:detail", args=[employee.pk]) + "?tab=goals"
    detail = reverse("goals:detail", args=[goal.pk])

    for user in (supervisor, employee):
        client.force_login(user)
        for url in (URL, tab, detail):
            text = client.get(url).text
            assert "Latest progress: 35%" in text
            assert "Latest progress: 60%" not in text
        # The other goals in the list and tab have no percent.
        assert "No percent reported yet" in client.get(tab).text
        assert "No percent reported yet" in client.get(URL).text


@pytest.mark.django_db
def test_list_and_tab_use_the_same_number_of_queries_for_any_number_of_goals(
    client, supervisor, employee, data, django_assert_num_queries
):
    tab = reverse("employees:detail", args=[employee.pk]) + "?tab=goals"
    client.force_login(supervisor)
    counts = {}
    for url in (URL, tab):
        with CaptureQueriesContext(connection) as queries:
            client.get(url)
        counts[url] = len(queries)

    for number in range(10):
        goal = make_goal(employee, supervisor, title=f"Extra {number}")
        services.add_update(goal, employee, percent=number)

    for url in (URL, tab):
        with django_assert_num_queries(counts[url]):
            client.get(url)


@pytest.mark.django_db
def test_the_list_is_paged_and_keeps_its_filters(client, supervisor, employee):
    for number in range(26):
        make_goal(employee, supervisor, title=f"Goal {number}")
    client.force_login(supervisor)

    first = client.get(f"{URL}?status=all&employee={employee.pk}")
    assert len(first.context["goals"]) == 25
    assert f"?status=all&employee={employee.pk}&page=2" in first.text.replace(
        "&amp;", "&"
    )
    second = client.get(f"{URL}?status=all&employee={employee.pk}&page=2")
    assert len(second.context["goals"]) == 1


@pytest.mark.django_db
def test_profile_goals_tab_is_scoped_and_lists_active_goals_first(
    client, supervisor, other_supervisor, employee, data
):
    tab = reverse("employees:detail", args=[employee.pk]) + "?tab=goals"

    for user in (supervisor, employee):
        client.force_login(user)
        shown = [goal.pk for goal in client.get(tab).context["goals"]]
        assert shown == [data[n].pk for n in ("overdue", "active", "cancelled")]

    client.force_login(other_supervisor)
    assert client.get(tab).status_code == 404


@pytest.mark.django_db
def test_goal_links_and_navigation_match_the_role(client, supervisor, employee, data):
    new = reverse("goals:new")
    tab = reverse("employees:detail", args=[employee.pk]) + "?tab=goals"

    client.force_login(supervisor)
    assert "Development goals" in client.get(URL).text
    assert new in client.get(URL).text
    assert f"{new}?employee={employee.pk}" in client.get(tab).text

    client.force_login(employee)
    assert "My goals" in client.get(URL).text
    assert new not in client.get(URL).text
    assert new not in client.get(tab).text
