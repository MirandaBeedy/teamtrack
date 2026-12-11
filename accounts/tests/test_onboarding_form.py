import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import User

URL = reverse("employees:new")
VALID = {
    "username": "new-hire",
    "first_name": "Quinn",
    "last_name": "Harper",
    "email": "new-hire@example.com",
    "employee_id": "E-NEW-1",
    "job_title": "Support Specialist",
    "department": "",
    "hire_date": "",
}


@pytest.mark.django_db
def test_supervisor_sees_the_add_employee_form(client, supervisor):
    client.force_login(supervisor)

    response = client.get(URL)

    assert response.status_code == 200
    for name in [
        "username",
        "first_name",
        "last_name",
        "email",
        "employee_id",
        "job_title",
        "department",
        "hire_date",
    ]:
        assert f'name="{name}"' in response.text
    assert 'name="supervisor"' not in response.text


@pytest.mark.django_db
def test_optional_fields_can_be_left_blank(client, supervisor):
    client.force_login(supervisor)

    response = client.post(URL, VALID)

    assert response.status_code == 200
    profile = Profile.objects.get(user__username="new-hire")
    assert profile.department == ""
    assert profile.hire_date is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"first_name": ""}, "first_name"),
        ({"last_name": ""}, "last_name"),
        ({"email": ""}, "email"),
        ({"email": "not-an-email"}, "email"),
        ({"username": ""}, "username"),
        ({"username": "has spaces"}, "username"),
        ({"employee_id": ""}, "employee_id"),
        ({"job_title": ""}, "job_title"),
        ({"hire_date": "not-a-date"}, "hire_date"),
    ],
)
def test_invalid_input_is_rejected_with_a_field_error(
    client, supervisor, changes, field
):
    client.force_login(supervisor)
    users_before = User.objects.count()

    response = client.post(URL, {**VALID, **changes})

    assert response.status_code == 200
    assert response.context["form"].errors.get(field)
    assert "temporary_password" not in response.context
    assert User.objects.count() == users_before


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field", "value_from"),
    [("username", "username"), ("employee_id", "employee_id")],
)
def test_duplicates_are_reported_on_the_right_field(
    client, supervisor, employee, field, value_from
):
    client.force_login(supervisor)
    existing = (
        employee.username if field == "username" else employee.profile.employee_id
    )
    users_before = User.objects.count()

    response = client.post(URL, {**VALID, field: existing})

    assert response.context["form"].errors.get(field)
    assert User.objects.count() == users_before


@pytest.mark.django_db
def test_new_employee_signs_in_and_must_change_password(client, supervisor):
    client.force_login(supervisor)
    password = client.post(URL, VALID).context["temporary_password"]
    client.logout()

    response = client.post(
        reverse("accounts:login"), {"username": "new-hire", "password": password}
    )
    assert response.status_code == 302
    response = client.get(reverse("dashboard:home"))

    assert response.status_code == 302
    assert response.url == reverse("accounts:password_change")


@pytest.mark.django_db
def test_new_employee_appears_in_the_supervisors_directory(client, supervisor):
    client.force_login(supervisor)
    client.post(URL, VALID)

    response = client.get(reverse("employees:list"))

    assert "Quinn Harper" in response.text
