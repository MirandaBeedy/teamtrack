import pytest
from django.core.exceptions import ValidationError

from accounts.models import Profile
from conftest import User


def unsaved_profile(username, role, supervisor):
    user = User.objects.create_user(username=username, password="x-pass-123")
    return Profile(
        user=user,
        role=role,
        supervisor=supervisor,
        employee_id=f"E-{username}",
        job_title="Analyst",
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role, supervisor_fixture, expected_message",
    [
        pytest.param(
            Profile.Role.EMPLOYEE,
            None,
            "An employee must have a supervisor.",
            id="employee-without-supervisor",
        ),
        pytest.param(
            Profile.Role.EMPLOYEE,
            "employee",
            "The supervisor must be a supervisor account.",
            id="employee-supervised-by-employee",
        ),
        pytest.param(
            Profile.Role.SUPERVISOR,
            "supervisor",
            "A supervisor can't have a supervisor.",
            id="supervisor-with-supervisor",
        ),
    ],
)
def test_invalid_role_assignment_is_rejected_with_readable_message(
    request, role, supervisor_fixture, expected_message
):
    supervisor = (
        request.getfixturevalue(supervisor_fixture) if supervisor_fixture else None
    )
    profile = unsaved_profile("new-person", role, supervisor)

    with pytest.raises(ValidationError) as exc_info:
        profile.full_clean()

    assert exc_info.value.message_dict["supervisor"] == [expected_message]


@pytest.mark.django_db
def test_valid_employee_profile_passes_full_clean(supervisor):
    profile = unsaved_profile("new-employee", Profile.Role.EMPLOYEE, supervisor)

    profile.full_clean()  # raises ValidationError if rejected


@pytest.mark.django_db
def test_valid_supervisor_profile_passes_full_clean():
    profile = unsaved_profile("new-supervisor", Profile.Role.SUPERVISOR, None)

    profile.full_clean()  # raises ValidationError if rejected
