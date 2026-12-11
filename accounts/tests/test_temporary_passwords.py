"""Temporary passwords: shown once in the POST response, stored only hashed.

The password is never put in the session, cookies, URLs, logs or any
plain-text field. Resubmitting a POST never creates or reveals another one.
"""

import logging

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.test import Client
from django.urls import reverse

from accounts.models import Profile
from conftest import User

NEW_EMPLOYEE = {
    "username": "new-hire",
    "first_name": "Quinn",
    "last_name": "Harper",
    "email": "new-hire@example.com",
    "employee_id": "E-NEW-1",
    "job_title": "Support Specialist",
    "department": "Customer Support",
    "hire_date": "2026-12-01",
}


def shown_password(response):
    """The temporary password the page displays, or None if it shows none."""
    context = response.context or {}
    password = context.get("temporary_password")
    if password:
        assert password in response.text
    return password


def assert_not_kept_anywhere(password, client, response):
    assert "no-store" in response.get("Cache-Control", "")
    assert password not in str(dict(client.session.items()))
    assert all(password not in morsel.value for morsel in client.cookies.values())
    assert password not in response.get("Location", "")


def assert_stored_only_as_hash(user, password):
    user.refresh_from_db()
    assert password not in user.password
    assert user.check_password(password)
    for value in Profile.objects.filter(user=user).values().get().values():
        assert password not in str(value)


# --- Adding an employee -----------------------------------------------------


@pytest.mark.django_db
def test_add_employee_shows_temporary_password_once_and_stores_only_hash(
    client, supervisor, other_supervisor, caplog
):
    client.force_login(supervisor)
    caplog.set_level(logging.DEBUG)
    # A crafted extra field can't place the new employee on another team.
    data = {**NEW_EMPLOYEE, "supervisor": other_supervisor.pk}

    response = client.post(reverse("employees:new"), data)

    password = shown_password(response)
    assert password, "the successful POST response must show the password"
    assert response.status_code == 200
    assert_not_kept_anywhere(password, client, response)
    assert password not in caplog.text

    user = User.objects.get(username="new-hire")
    assert_stored_only_as_hash(user, password)
    assert user.is_active
    assert user.profile.role == Profile.Role.EMPLOYEE
    assert user.profile.supervisor == supervisor
    assert user.profile.must_change_password is True

    # Revisiting never shows it again.
    for url in [
        reverse("employees:new"),
        reverse("employees:detail", args=[user.pk]),
    ]:
        assert password not in client.get(url).text

    # Resubmitting the same POST (a browser refresh) creates nothing new and
    # reveals no password.
    users_before = User.objects.count()
    resubmitted = client.post(reverse("employees:new"), data)
    assert shown_password(resubmitted) is None
    assert User.objects.count() == users_before
    assert_stored_only_as_hash(user, password)


@pytest.mark.django_db
def test_each_new_employee_gets_a_different_temporary_password(client, supervisor):
    client.force_login(supervisor)
    second = {**NEW_EMPLOYEE, "username": "new-hire-2", "employee_id": "E-NEW-2"}

    first_password = shown_password(client.post(reverse("employees:new"), NEW_EMPLOYEE))
    second_password = shown_password(client.post(reverse("employees:new"), second))

    assert first_password and second_password
    assert first_password != second_password


# --- Resetting a password ---------------------------------------------------


def reset_token(client, employee):
    response = client.get(reverse("employees:reset_password", args=[employee.pk]))
    return response.context["token"]


@pytest.mark.django_db
def test_reset_shows_new_password_once_and_ends_existing_sessions(
    client, supervisor, employee
):
    employee_client = Client()
    employee_client.force_login(employee)
    assert employee_client.get(reverse("dashboard:home")).status_code == 200
    client.force_login(supervisor)
    url = reverse("employees:reset_password", args=[employee.pk])
    token = reset_token(client, employee)

    response = client.post(url, {"token": token})

    password = shown_password(response)
    assert password, "the successful POST response must show the password"
    assert response.status_code == 200
    assert_not_kept_anywhere(password, client, response)
    assert_stored_only_as_hash(employee, password)
    assert not employee.check_password("emp-alpha-pass-123")
    assert employee.profile.must_change_password is True

    # The employee's existing session has ended.
    response = employee_client.get(reverse("dashboard:home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))

    # Revisiting the reset page never shows the password again.
    assert password not in client.get(url).text

    # Resubmitting the same POST is refused: the token was single-use.
    password_hash = User.objects.get(pk=employee.pk).password
    resubmitted = client.post(url, {"token": token})
    assert shown_password(resubmitted) is None
    assert User.objects.get(pk=employee.pk).password == password_hash


@pytest.mark.django_db
@pytest.mark.parametrize("token", ["", "not-a-real-token"])
def test_reset_without_a_valid_token_changes_nothing(
    client, supervisor, employee, token
):
    client.force_login(supervisor)

    response = client.post(
        reverse("employees:reset_password", args=[employee.pk]), {"token": token}
    )

    assert shown_password(response) is None
    employee.refresh_from_db()
    assert employee.check_password("emp-alpha-pass-123")
    assert employee.profile.must_change_password is False


# --- Ownership --------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("actor", "expected_status"),
    [("other_supervisor", 404), ("employee", 403)],
)
def test_only_the_current_supervisor_can_reset(
    request, client, employee, actor, expected_status
):
    client.force_login(request.getfixturevalue(actor))
    url = reverse("employees:reset_password", args=[employee.pk])
    token = default_token_generator.make_token(employee)

    assert client.get(url).status_code == expected_status
    response = client.post(url, {"token": token})

    assert response.status_code == expected_status
    employee.refresh_from_db()
    assert employee.check_password("emp-alpha-pass-123")
    assert employee.profile.must_change_password is False


@pytest.mark.django_db
def test_employee_cannot_add_employees(client, employee):
    client.force_login(employee)
    users_before = User.objects.count()

    assert client.get(reverse("employees:new")).status_code == 403
    response = client.post(reverse("employees:new"), NEW_EMPLOYEE)

    assert response.status_code == 403
    assert User.objects.count() == users_before
