import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from accounts.models import Profile
from conftest import User


@pytest.mark.django_db
def test_saving_a_user_creates_no_profile():
    user = User.objects.create_user(username="plain-user", password="x-pass-123")

    assert not Profile.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_employee_id_is_required(supervisor):
    user = User.objects.create_user(username="new-person", password="x-pass-123")
    profile = Profile(
        user=user,
        role=Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        employee_id="",
        job_title="Analyst",
    )

    with pytest.raises(ValidationError) as exc_info:
        profile.full_clean()

    assert "employee_id" in exc_info.value.message_dict


@pytest.mark.django_db
def test_job_title_is_required(supervisor):
    user = User.objects.create_user(username="new-person", password="x-pass-123")
    profile = Profile(
        user=user,
        role=Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        employee_id="E-new",
        job_title="",
    )

    with pytest.raises(ValidationError) as exc_info:
        profile.full_clean()

    assert "job_title" in exc_info.value.message_dict


@pytest.mark.django_db
def test_duplicate_employee_id_is_rejected_by_validation(supervisor, employee):
    user = User.objects.create_user(username="new-person", password="x-pass-123")
    duplicate = Profile(
        user=user,
        role=Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        employee_id=employee.profile.employee_id,
        job_title="Analyst",
    )

    with pytest.raises(ValidationError) as exc_info:
        duplicate.full_clean()

    assert "employee_id" in exc_info.value.message_dict


@pytest.mark.django_db
def test_duplicate_employee_id_is_rejected_by_database(supervisor, employee):
    user = User.objects.create_user(username="new-person", password="x-pass-123")

    with pytest.raises(IntegrityError):
        Profile.objects.create(
            user=user,
            role=Profile.Role.EMPLOYEE,
            supervisor=supervisor,
            employee_id=employee.profile.employee_id,
            job_title="Analyst",
        )


@pytest.mark.django_db
def test_supervisor_with_direct_reports_cannot_be_deleted(supervisor, employee):
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        supervisor.delete()
