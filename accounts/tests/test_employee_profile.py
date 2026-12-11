from datetime import date

import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import User


@pytest.fixture
def detailed_employee(supervisor, employee):
    User.objects.filter(pk=employee.pk).update(
        first_name="Jordan", last_name="Ellis", email="jellis@example.com"
    )
    User.objects.filter(pk=supervisor.pk).update(first_name="Morgan", last_name="Reyes")
    Profile.objects.filter(user=employee).update(
        employee_id="TT-2001",
        job_title="Support Specialist",
        department="Customer Support",
        hire_date=date(2023, 1, 9),
    )
    return employee


def profile_url(user, **params):
    url = reverse("employees:detail", args=[user.pk])
    return url + (
        "?" + "&".join(f"{k}={v}" for k, v in params.items()) if params else ""
    )


@pytest.mark.django_db
@pytest.mark.parametrize("viewer", ["supervisor", "employee"])
def test_profile_shows_all_details(request, client, detailed_employee, viewer):
    client.force_login(request.getfixturevalue(viewer))

    response = client.get(profile_url(detailed_employee))

    for text in [
        "Jordan Ellis",
        "jellis@example.com",
        "TT-2001",
        "Support Specialist",
        "Customer Support",
        "January 9, 2023",
        "Morgan Reyes",
    ]:
        assert text in response.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("tab", "empty_text"),
    [
        (None, "No coaching records yet."),
        ("coaching", "No coaching records yet."),
        ("training", "No training assignments yet."),
        ("goals", "No development goals yet."),
        ("sessions", "No uptraining sessions yet."),
        ("bogus", "No coaching records yet."),
    ],
)
def test_profile_tabs_show_empty_states(client, supervisor, employee, tab, empty_text):
    client.force_login(supervisor)

    response = client.get(profile_url(employee, **({"tab": tab} if tab else {})))

    assert response.status_code == 200
    assert empty_text in response.text
    for label in ["Coaching", "Training", "Goals", "Sessions"]:
        assert f">{label}</a>" in response.text


@pytest.mark.django_db
def test_supervisor_sees_management_actions(client, supervisor, employee):
    client.force_login(supervisor)

    response = client.get(profile_url(employee))

    reset_url = reverse("employees:reset_password", args=[employee.pk])
    assert f'href="{reset_url}"' in response.text
    assert f'href="{reverse("employees:list")}"' in response.text


@pytest.mark.django_db
def test_employee_sees_own_profile_read_only(client, employee):
    client.force_login(employee)

    response = client.get(profile_url(employee))

    assert response.status_code == 200
    assert "My profile" in response.text
    for url_name in ["employees:list", "employees:new"]:
        assert f'href="{reverse(url_name)}"' not in response.text
    reset_url = reverse("employees:reset_password", args=[employee.pk])
    assert f'href="{reset_url}"' not in response.text
