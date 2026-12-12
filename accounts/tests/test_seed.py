from io import StringIO

import pytest
from django.core.management import call_command

from accounts.models import Profile
from conftest import User


@pytest.mark.django_db
def test_seed_twice_creates_no_duplicates_and_keeps_hand_edits():
    call_command("seed", stdout=StringIO())
    counts_after_first_run = (User.objects.count(), Profile.objects.count())

    # Edit a seeded user and profile by hand between runs, as a developer
    # might while trying out the app.
    profile = Profile.objects.get(employee_id="TT-2001")
    profile.job_title = "Edited Job Title"
    profile.save()
    User.objects.filter(pk=profile.user_id).update(email="edited@example.com")

    call_command("seed", stdout=StringIO())

    assert (User.objects.count(), Profile.objects.count()) == counts_after_first_run
    profile.refresh_from_db()
    profile.user.refresh_from_db()
    assert profile.job_title == "Edited Job Title"
    assert profile.user.email == "edited@example.com"


def run_seed():
    out, err = StringIO(), StringIO()
    call_command("seed", stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


@pytest.mark.django_db
def test_seed_keeps_a_manually_changed_password():
    run_seed()
    user = User.objects.get(username="jellis")
    user.set_password("my-own-new-password-42")
    user.save()

    run_seed()

    user.refresh_from_db()
    assert user.check_password("my-own-new-password-42")


@pytest.mark.django_db
def test_seed_reports_existing_username_without_profile_and_leaves_it_alone():
    existing = User.objects.create_user(
        username="mreyes", password="x-pass-123", email="real@example.org"
    )

    _, err = run_seed()

    existing.refresh_from_db()
    assert not Profile.objects.filter(user=existing).exists()
    assert existing.email == "real@example.org"
    assert "Conflict: username 'mreyes'" in err
    # Morgan Reyes's demo team isn't attached to the unrelated account.
    assert not Profile.objects.filter(supervisor=existing).exists()
    assert "supervisor 'mreyes' was skipped" in err


@pytest.mark.django_db
def test_seed_reports_existing_username_with_different_employee_id(supervisor):
    User.objects.filter(pk=supervisor.pk).update(username="pnatarajan")

    _, err = run_seed()

    supervisor.refresh_from_db()
    assert supervisor.profile.employee_id == "E-sup-alpha"
    assert "username 'pnatarajan'" in err
    assert "'E-sup-alpha', not the demo ID 'TT-1002'" in err


@pytest.mark.django_db
def test_seed_reports_employee_id_taken_by_another_account(supervisor):
    Profile.objects.filter(user=supervisor).update(employee_id="TT-2001")

    _, err = run_seed()

    assert not User.objects.filter(username="jellis").exists()
    assert Profile.objects.get(employee_id="TT-2001").user == supervisor
    assert "employee ID 'TT-2001' is already used by another account" in err


@pytest.mark.django_db
def test_seed_without_conflicts_reports_none():
    out, err = run_seed()

    assert err == ""
    assert "0 skipped due to conflicts" in out


@pytest.mark.django_db
def test_seed_creates_two_supervisors_with_separate_complete_teams():
    run_seed()

    supervisors = Profile.objects.filter(role=Profile.Role.SUPERVISOR)
    employees = Profile.objects.filter(role=Profile.Role.EMPLOYEE)
    assert supervisors.count() == 2
    assert employees.count() >= 4
    for supervisor in supervisors:
        assert employees.filter(supervisor=supervisor.user).count() >= 2

    for profile in Profile.objects.select_related("user"):
        profile.full_clean()
        user = profile.user
        assert user.first_name and user.last_name
        assert user.email.endswith("@example.com")
        assert profile.employee_id and profile.job_title
        assert profile.department and profile.hire_date
        assert not profile.must_change_password
        assert user.check_password("TeamTrackDemo1!")


@pytest.mark.django_db
def test_seed_gives_one_team_enough_people_to_page_the_directory():
    run_seed()

    team = Profile.objects.filter(supervisor__username="mreyes")
    assert team.count() > 25
    assert team.values("department").distinct().count() >= 3


@pytest.mark.django_db
def test_seed_adds_one_deactivated_employee_and_leaves_a_reactivated_one_alone():
    run_seed()

    rowan = User.objects.get(username="rhale")
    assert not rowan.is_active
    assert rowan.profile.employee_id == "TT-3004"
    assert rowan.profile.supervisor.username == "pnatarajan"
    assert User.objects.filter(is_active=False).count() == 1

    # Reactivated by an administrator: a later seed run leaves it active.
    User.objects.filter(pk=rowan.pk).update(is_active=True)
    run_seed()
    rowan.refresh_from_db()
    assert rowan.is_active
