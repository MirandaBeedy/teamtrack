from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_assignment, make_course, make_user
from training.models import TrainingAssignment

URL = reverse("training:assignment_list")
TODAY = timezone.localdate()


@pytest.fixture
def data(supervisor, other_supervisor, employee):
    """Open, overdue and completed assignments, plus one on another team."""
    teammate = make_user("emp-beta", Profile.Role.EMPLOYEE, supervisor=supervisor)
    outsider = make_user(
        "emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor
    )
    one = make_course(supervisor, title="Course One")
    two = make_course(supervisor, title="Course Two")
    return {
        "teammate": teammate,
        "one": one,
        "two": two,
        "open": make_assignment(
            employee, one, supervisor, due_date=TODAY + timedelta(days=5)
        ),
        "due_today": make_assignment(teammate, one, supervisor, due_date=TODAY),
        "overdue": make_assignment(
            employee, two, supervisor, due_date=TODAY - timedelta(days=1)
        ),
        "completed": make_assignment(
            teammate,
            two,
            supervisor,
            due_date=TODAY - timedelta(days=9),
            completed_at=timezone.now(),
        ),
        "outsider": make_assignment(outsider, one, other_supervisor),
    }


def listed(client, query=""):
    return {a.pk for a in client.get(f"{URL}?{query}").context["assignments"]}


def pks(data, *names):
    return {data[name].pk for name in names}


@pytest.mark.django_db
def test_overdue_is_calculated_from_due_date_and_completion(data):
    assert data["overdue"].is_overdue
    assert not data["due_today"].is_overdue
    assert not data["open"].is_overdue
    assert not data["completed"].is_overdue  # past due, but complete
    overdue = TrainingAssignment.objects.overdue().values_list("pk", flat=True)
    assert set(overdue) == {data["overdue"].pk}


@pytest.mark.django_db
def test_supervisor_sees_only_their_teams_assignments(client, supervisor, data):
    client.force_login(supervisor)

    assert listed(client, "status=all") == pks(
        data, "open", "due_today", "overdue", "completed"
    )


@pytest.mark.django_db
def test_employee_sees_only_their_own_assignments(client, employee, data):
    client.force_login(employee)

    assert listed(client, "status=all") == pks(data, "open", "overdue")
    # Asking for someone else's assignments shows nothing.
    assert listed(client, f"status=all&employee={data['teammate'].pk}") == set()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query, expected",
    [
        ("", ("open", "due_today", "overdue")),
        ("status=open", ("open", "due_today", "overdue")),
        ("status=overdue", ("overdue",)),
        ("status=completed", ("completed",)),
        ("status=all", ("open", "due_today", "overdue", "completed")),
        ("status=bogus", ("open", "due_today", "overdue")),
    ],
)
def test_status_filter(client, supervisor, data, query, expected):
    client.force_login(supervisor)

    assert listed(client, query) == pks(data, *expected)


@pytest.mark.django_db
def test_employee_and_course_filters(client, supervisor, employee, data):
    client.force_login(supervisor)

    assert listed(client, f"status=all&employee={employee.pk}") == pks(
        data, "open", "overdue"
    )
    assert listed(client, f"status=all&course={data['two'].pk}") == pks(
        data, "overdue", "completed"
    )
    assert listed(
        client, f"status=all&employee={employee.pk}&course={data['one'].pk}"
    ) == pks(data, "open")


@pytest.mark.django_db
def test_another_supervisors_employee_filter_matches_nothing(
    client, other_supervisor, employee, data
):
    client.force_login(other_supervisor)

    assert listed(client, f"status=all&employee={employee.pk}") == set()


@pytest.mark.django_db
def test_deactivated_employees_are_listed_only_on_request(
    client, supervisor, employee, data
):
    employee.is_active = False
    employee.save()
    client.force_login(supervisor)

    assert listed(client, "status=all") == pks(data, "due_today", "completed")
    assert listed(client, "status=all&inactive=1") == pks(
        data, "open", "due_today", "overdue", "completed"
    )


@pytest.mark.django_db
def test_actions_shown_match_the_role(client, supervisor, employee, data):
    reopen = reverse("training:assignment_reopen", args=[data["completed"].pk])
    complete = reverse("training:assignment_complete", args=[data["open"].pk])

    client.force_login(supervisor)
    text = client.get(f"{URL}?status=all").text
    assert reopen in text
    assert complete not in text

    client.force_login(employee)
    text = client.get(f"{URL}?status=all").text
    assert complete in text
    assert "/reopen/" not in text


@pytest.mark.django_db
def test_overdue_items_are_flagged_with_text(client, employee, data):
    client.force_login(employee)

    text = client.get(URL).text

    assert "Overdue" in text


@pytest.mark.django_db
def test_profile_training_tab_lists_the_employees_assignments(
    client, supervisor, employee, data
):
    url = reverse("employees:detail", args=[employee.pk]) + "?tab=training"

    client.force_login(supervisor)
    shown = {a.pk for a in client.get(url).context["training_assignments"]}
    assert shown == pks(data, "open", "overdue")

    client.force_login(employee)
    shown = {a.pk for a in client.get(url).context["training_assignments"]}
    assert shown == pks(data, "open", "overdue")


@pytest.mark.django_db
def test_profile_training_tab_is_out_of_scope_for_other_supervisors(
    client, other_supervisor, employee, data
):
    client.force_login(other_supervisor)

    url = reverse("employees:detail", args=[employee.pk]) + "?tab=training"
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_navigation_links_to_assignments(client, supervisor, employee):
    client.force_login(supervisor)
    assert "Assignments" in client.get(URL).text
    client.force_login(employee)
    assert "My training" in client.get(URL).text
