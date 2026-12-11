from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_user
from goals import services
from goals.models import Goal

URL = reverse("goals:new")
TODAY = timezone.localdate()


def form_data(employee, **overrides):
    return {
        "employee": employee.pk,
        "title": "Lead a team huddle",
        "description": "Plan and run one weekly huddle.",
        "success_criteria": "Two huddles in a row.",
        "target_date": (TODAY + timedelta(days=30)).isoformat(),
        **overrides,
    }


@pytest.mark.django_db
def test_supervisor_creates_a_goal_the_employee_sees_right_away(
    client, supervisor, employee
):
    client.force_login(supervisor)

    response = client.post(URL, form_data(employee))

    goal = Goal.objects.get()
    assert response.status_code == 302
    assert response.url == reverse("goals:detail", args=[goal.pk])
    assert (goal.employee, goal.created_by) == (employee, supervisor)
    assert goal.status == Goal.Status.ACTIVE
    assert goal.closed_at is None
    assert goal.success_criteria == "Two huddles in a row."

    client.force_login(employee)
    assert client.get(response.url).status_code == 200
    assert "Lead a team huddle" in client.get(reverse("goals:list")).text


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["employee", "title", "description", "target_date"])
@pytest.mark.parametrize("value", ["", "   "])
def test_required_fields(client, supervisor, employee, field, value):
    client.force_login(supervisor)

    response = client.post(URL, form_data(employee) | {field: value})

    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert not Goal.objects.exists()


@pytest.mark.django_db
def test_success_criteria_are_optional(client, supervisor, employee):
    client.force_login(supervisor)

    client.post(URL, form_data(employee, success_criteria=""))

    assert Goal.objects.get().success_criteria == ""


@pytest.mark.django_db
@pytest.mark.parametrize(("days", "accepted"), [(-1, False), (0, True), (1, True)])
def test_target_date_is_today_or_later(client, supervisor, employee, days, accepted):
    client.force_login(supervisor)
    target = (TODAY + timedelta(days=days)).isoformat()

    response = client.post(URL, form_data(employee, target_date=target))

    assert Goal.objects.exists() is accepted
    if not accepted:
        assert response.context["form"].errors["target_date"] == [
            "The target date can't be in the past."
        ]


@pytest.mark.django_db
def test_the_form_offers_only_the_supervisors_active_employees(
    client, supervisor, other_supervisor, employee
):
    inactive = make_user(
        "emp-gone", Profile.Role.EMPLOYEE, supervisor=supervisor, is_active=False
    )
    outsider = make_user(
        "emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor
    )
    client.force_login(supervisor)

    form = client.get(URL).context["form"]
    assert list(form.fields["employee"].queryset) == [employee]

    # A crafted POST naming anyone else creates nothing.
    for person in (inactive, outsider, other_supervisor, supervisor):
        response = client.post(URL, form_data(person))
        assert response.status_code == 200
        assert "employee" in response.context["form"].errors
    assert not Goal.objects.exists()


@pytest.mark.django_db
def test_the_employee_is_preselected_from_the_profile_link(
    client, supervisor, employee
):
    client.force_login(supervisor)

    text = client.get(f"{URL}?employee={employee.pk}").text

    assert f'<option value="{employee.pk}" selected>' in text


@pytest.mark.django_db
def test_employees_cannot_create_goals(client, employee):
    client.force_login(employee)

    assert client.get(URL).status_code == 403
    assert client.post(URL, form_data(employee)).status_code == 403
    assert not Goal.objects.exists()


@pytest.mark.django_db
def test_anonymous_users_are_sent_to_login(client):
    assert client.get(URL).url.startswith(reverse("accounts:login"))


@pytest.mark.django_db
def test_the_service_checks_the_creator_and_the_team(
    supervisor, other_supervisor, employee
):
    fields = {"title": "T", "description": "D", "target_date": TODAY}

    with pytest.raises(PermissionDenied):
        services.create_goal(employee, employee, **fields)
    with pytest.raises(ValidationError) as caught:
        services.create_goal(other_supervisor, employee, **fields)
    assert "employee" in caught.value.message_dict
    assert not Goal.objects.exists()
