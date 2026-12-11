import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import User, make_user


@pytest.fixture
def people(supervisor, other_supervisor, employee):
    """Two teams: sup-alpha leads emp-alpha and emp-alpha2; sup-beta leads emp-beta."""
    return {
        "supervisor": supervisor,
        "other_supervisor": other_supervisor,
        "employee": employee,
        "teammate": make_user(
            "emp-alpha2", Profile.Role.EMPLOYEE, supervisor=supervisor
        ),
        "other_employee": make_user(
            "emp-beta", Profile.Role.EMPLOYEE, supervisor=other_supervisor
        ),
    }


def transfer(employee, new_supervisor):
    """Change the employee's supervisor, as an administrator does in admin."""
    profile = employee.profile
    profile.supervisor = new_supervisor
    profile.full_clean()
    profile.save()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("viewer", "target", "transferred", "expected_status"),
    [
        # A supervisor reaches only their current employees.
        ("supervisor", "employee", False, 200),
        ("supervisor", "other_employee", False, 404),
        ("supervisor", "other_supervisor", False, 404),
        # An employee reaches only themself, read-only.
        ("employee", "employee", False, 200),
        ("employee", "teammate", False, 404),
        ("employee", "other_employee", False, 404),
        ("employee", "supervisor", False, 404),
        # After emp-alpha moves to sup-beta, access follows the employee.
        ("other_supervisor", "employee", True, 200),
        ("supervisor", "employee", True, 404),
        ("employee", "employee", True, 200),
    ],
)
def test_employee_profile_is_reachable_only_within_scope(
    client, people, viewer, target, transferred, expected_status
):
    if transferred:
        transfer(people["employee"], people["other_supervisor"])
    client.force_login(people[viewer])

    response = client.get(reverse("employees:detail", args=[people[target].pk]))

    assert response.status_code == expected_status


@pytest.mark.django_db
def test_supervisor_still_reaches_own_inactive_employee(client, people):
    employee = people["employee"]
    employee.is_active = False
    employee.save()
    client.force_login(people["supervisor"])

    response = client.get(reverse("employees:detail", args=[employee.pk]))

    assert response.status_code == 200


@pytest.mark.django_db
def test_supervisor_change_saved_in_admin_moves_access(client, people):
    from accounts.tests.test_admin import inline_data, profile_formset

    site_admin = User.objects.create_superuser(username="site-admin", password="x")
    employee = people["employee"]
    formset = profile_formset(
        site_admin,
        employee,
        inline_data(employee, supervisor=str(people["other_supervisor"].pk)),
    )
    assert formset.is_valid(), formset.errors
    formset.save()
    url = reverse("employees:detail", args=[employee.pk])

    client.force_login(people["other_supervisor"])
    assert client.get(url).status_code == 200
    client.force_login(people["supervisor"])
    assert client.get(url).status_code == 404
