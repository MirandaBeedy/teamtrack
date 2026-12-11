import pytest
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from accounts import services
from accounts.models import Profile
from conftest import User

NEW = {
    "username": "new-hire",
    "first_name": "Quinn",
    "last_name": "Harper",
    "email": "new-hire@example.com",
    "employee_id": "E-NEW-1",
    "job_title": "Support Specialist",
}


@pytest.mark.django_db
def test_failed_profile_validation_leaves_no_orphaned_user(supervisor, employee):
    users_before = User.objects.count()

    with pytest.raises(ValidationError) as error:
        services.onboard_employee(
            supervisor, **{**NEW, "employee_id": employee.profile.employee_id}
        )

    assert "employee_id" in error.value.message_dict
    assert User.objects.count() == users_before
    assert not User.objects.filter(username="new-hire").exists()


@pytest.mark.django_db
def test_failure_while_saving_the_profile_rolls_back_the_user(supervisor, monkeypatch):
    # Simulates a concurrent insert taking the employee ID between validation
    # and the write: the profile save fails after the user row was written.
    def failing_save(self, *args, **kwargs):
        raise IntegrityError("UNIQUE constraint failed: accounts_profile.employee_id")

    monkeypatch.setattr(Profile, "save", failing_save)

    with pytest.raises(IntegrityError):
        services.onboard_employee(supervisor, **NEW)

    assert not User.objects.filter(username="new-hire").exists()


@pytest.mark.django_db
def test_failure_during_reset_rolls_back_the_password(employee, monkeypatch):
    token = default_token_generator.make_token(employee)

    def failing_save(self, *args, **kwargs):
        raise IntegrityError("simulated failure")

    monkeypatch.setattr(Profile, "save", failing_save)

    with pytest.raises(IntegrityError):
        services.reset_password(employee, token)

    employee.refresh_from_db()
    assert employee.check_password("emp-alpha-pass-123")


@pytest.mark.django_db
def test_reset_token_works_only_once(employee):
    token = default_token_generator.make_token(employee)

    first = services.reset_password(employee, token)

    with pytest.raises(services.InvalidResetToken):
        services.reset_password(employee, token)
    employee.refresh_from_db()
    assert employee.check_password(first)


@pytest.mark.django_db
def test_temporary_passwords_pass_django_validation_and_vary(employee):
    passwords = {services.generate_temporary_password(employee) for _ in range(50)}

    assert len(passwords) == 50
    for password in passwords:
        validate_password(password, employee)  # raises if any validator fails
        assert len(password) == services.TEMPORARY_PASSWORD_LENGTH
        assert not set(password) & set("0O1lI")


def test_temporary_passwords_come_from_secrets(monkeypatch):
    calls = []
    real_choice = services.secrets.choice

    def spy(seq):
        calls.append(seq)
        return real_choice(seq)

    monkeypatch.setattr(services.secrets, "choice", spy)

    services.generate_temporary_password()

    assert len(calls) >= services.TEMPORARY_PASSWORD_LENGTH
