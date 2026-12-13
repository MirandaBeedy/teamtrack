"""Coaching list: the employee filter and the inactive filter (Phase 10)."""

import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import make_coaching_record, make_user

LIST = reverse("coaching:list")


def listed(client, query=""):
    return {r.notes for r in client.get(f"{LIST}{query}").context["records"]}


@pytest.mark.django_db
def test_the_employee_filter_narrows_the_list(client, supervisor, employee):
    second = make_user("emp-second", Profile.Role.EMPLOYEE, supervisor=supervisor)
    make_coaching_record(employee, supervisor, notes="Alpha")
    make_coaching_record(second, supervisor, notes="Second")
    client.force_login(supervisor)

    assert listed(client, f"?employee={employee.pk}") == {"Alpha"}


@pytest.mark.django_db
def test_an_out_of_scope_employee_filter_shows_nothing(
    client, supervisor, other_supervisor, employee
):
    outsider = make_user("emp-out", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    make_coaching_record(outsider, other_supervisor, notes="Not yours")
    make_coaching_record(employee, supervisor, notes="Alpha")
    client.force_login(supervisor)

    assert listed(client, f"?employee={outsider.pk}") == set()


@pytest.mark.django_db
def test_deactivated_employees_records_are_hidden_unless_inactive_is_set(
    client, supervisor, employee
):
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    make_coaching_record(employee, supervisor, notes="Alpha")
    make_coaching_record(departed, supervisor, acknowledged=True, notes="History")
    departed.is_active = False
    departed.save()
    client.force_login(supervisor)

    assert listed(client) == {"Alpha"}
    assert listed(client, "?inactive=1") == {"Alpha", "History"}
    assert listed(client, f"?inactive=1&employee={departed.pk}") == {"History"}
