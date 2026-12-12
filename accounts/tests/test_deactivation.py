"""Behavior 3 (TDD): a supervisor deactivates one of their own employees.

Every test goes through the real views: a GET shows a confirmation page and
changes nothing; only a POST deactivates.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from coaching.models import CoachingRecord
from conftest import (
    User,
    make_assignment,
    make_coaching_record,
    make_course,
    make_goal,
    make_session,
    make_user,
)
from goals.models import Goal, GoalUpdate
from scheduling.models import SessionAttendee, TrainingSession
from training.models import TrainingAssignment

A = SessionAttendee.Attendance


def hours_from_now(hours):
    return (timezone.now() + timedelta(hours=hours)).replace(second=0, microsecond=0)


def deactivate_url(employee):
    return reverse("employees:deactivate", args=[employee.pk])


def attendee_ids(session):
    return set(session.attendees.values_list("employee_id", flat=True))


def snapshot(employee):
    """Everything an unauthorized or GET request must leave unchanged."""
    employee.refresh_from_db()
    return {
        "is_active": employee.is_active,
        "sessions": list(TrainingSession.objects.order_by("pk").values()),
        "attendees": list(SessionAttendee.objects.order_by("pk").values()),
        "coaching": list(CoachingRecord.objects.order_by("pk").values()),
        "assignments": list(TrainingAssignment.objects.order_by("pk").values()),
        "goals": list(Goal.objects.order_by("pk").values()),
        "updates": list(GoalUpdate.objects.order_by("pk").values()),
    }


@pytest.fixture
def teammate(supervisor):
    return make_user("emp-teammate", Profile.Role.EMPLOYEE, supervisor=supervisor)


@pytest.fixture
def world(supervisor, employee, teammate):
    """The employee's sessions and development records."""
    past = make_session(
        supervisor, [employee, teammate], hours_from_now(-49), hours_from_now(-48)
    )
    past.attendees.filter(employee=employee).update(attendance=A.ATTENDED)
    goal = make_goal(employee, supervisor)
    GoalUpdate.objects.create(goal=goal, author=employee, text="Halfway.", percent=50)
    return {
        "past": past,
        "in_progress": make_session(
            supervisor, [employee], hours_from_now(-1), hours_from_now(1)
        ),
        "future_group": make_session(
            supervisor, [employee, teammate], hours_from_now(48), hours_from_now(49)
        ),
        "future_individual": make_session(
            supervisor, [employee], hours_from_now(72), hours_from_now(73)
        ),
        "cancelled": make_session(
            supervisor,
            [employee],
            hours_from_now(96),
            hours_from_now(97),
            status=TrainingSession.Status.CANCELLED,
        ),
        "coaching": make_coaching_record(employee, supervisor, acknowledged=True),
        "assignment": make_assignment(employee, make_course(supervisor), supervisor),
        "goal": goal,
    }


@pytest.mark.django_db
def test_supervisor_deactivates_own_employee_after_confirming(
    client, supervisor, employee, teammate, world
):
    client.force_login(supervisor)
    before = snapshot(employee)

    # GET only asks for confirmation.
    page = client.get(deactivate_url(employee))
    assert page.status_code == 200
    assert "Deactivate" in page.text
    assert f'action="{deactivate_url(employee)}"' in page.text
    assert snapshot(employee) == before

    # POST deactivates and returns to the profile.
    response = client.post(deactivate_url(employee))
    assert response.status_code == 302
    assert response.url == reverse("employees:detail", args=[employee.pk])
    employee.refresh_from_db()
    assert not employee.is_active

    # The shared cleanup ran on future sessions...
    group = TrainingSession.objects.get(pk=world["future_group"].pk)
    assert attendee_ids(group) == {teammate.pk}
    assert group.status == TrainingSession.Status.SCHEDULED
    emptied = TrainingSession.objects.get(pk=world["future_individual"].pk)
    assert attendee_ids(emptied) == set()
    assert emptied.status == TrainingSession.Status.CANCELLED
    assert emptied.cancelled_at is not None

    # ...and left history alone.
    assert world["past"].attendees.get(employee=employee).attendance == A.ATTENDED
    assert attendee_ids(world["in_progress"]) == {employee.pk}
    assert attendee_ids(world["cancelled"]) == {employee.pk}

    # Development records are untouched.
    after = snapshot(employee)
    for key in ("coaching", "assignments", "goals", "updates"):
        assert after[key] == before[key], key


@pytest.mark.django_db
def test_deactivated_employee_cannot_sign_in_or_keep_their_session(
    client, supervisor, employee
):
    from django.test import Client

    employee_client = Client()
    employee_client.force_login(employee)
    assert employee_client.get(reverse("dashboard:home")).status_code == 200

    client.force_login(supervisor)
    client.post(deactivate_url(employee))

    # The existing session no longer reaches protected pages...
    response = employee_client.get(reverse("dashboard:home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))
    # ...and signing in again is refused.
    assert not Client().login(
        username=employee.username, password=f"{employee.username}-pass-123"
    )


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "post"])
def test_deactivate_is_refused_outside_scope_and_for_employees(
    client, other_supervisor, employee, world, method
):
    before = snapshot(employee)

    client.force_login(other_supervisor)
    assert getattr(client, method)(deactivate_url(employee)).status_code == 404

    client.force_login(employee)
    assert getattr(client, method)(deactivate_url(employee)).status_code == 403

    assert snapshot(employee) == before


# --- Regression coverage --------------------------------------------------


def profile_url(employee):
    return reverse("employees:detail", args=[employee.pk])


@pytest.mark.django_db
def test_deactivating_again_changes_nothing(client, supervisor, employee, world):
    client.force_login(supervisor)
    client.post(deactivate_url(employee))
    after_first = snapshot(employee)

    for method in ("get", "post"):
        response = getattr(client, method)(deactivate_url(employee), follow=True)
        assert response.redirect_chain[-1][0] == profile_url(employee)
        assert "already deactivated" in response.text

    assert snapshot(employee) == after_first


@pytest.mark.django_db
def test_a_stale_confirmation_page_cannot_deactivate_a_transferred_employee(
    client, supervisor, other_supervisor, employee, world
):
    from accounts.tests.test_scoping import transfer

    client.force_login(supervisor)
    assert client.get(deactivate_url(employee)).status_code == 200
    transfer(employee, other_supervisor)
    before = snapshot(employee)

    assert client.post(deactivate_url(employee)).status_code == 404
    assert snapshot(employee) == before


@pytest.mark.django_db
def test_the_service_rechecks_team_and_status_inside_its_transaction(
    supervisor, other_supervisor, employee
):
    from django.core.exceptions import PermissionDenied

    from accounts import services
    from accounts.tests.test_scoping import transfer

    stale = User.objects.get(pk=employee.pk)  # loaded before the changes
    transfer(employee, other_supervisor)
    with pytest.raises(PermissionDenied):
        services.deactivate_employee(stale, supervisor)

    services.deactivate_employee(employee, other_supervisor)
    with pytest.raises(services.EmployeeAlreadyInactive):
        services.deactivate_employee(stale, other_supervisor)
    with pytest.raises(PermissionDenied):
        services.deactivate_employee(employee, employee)


@pytest.mark.django_db
def test_a_post_without_a_valid_csrf_token_changes_nothing(supervisor, employee, world):
    from django.test import Client

    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(supervisor)
    before = snapshot(employee)

    response = csrf_client.post(deactivate_url(employee))

    assert response.status_code == 403
    assert snapshot(employee) == before


@pytest.mark.django_db
def test_a_cleanup_failure_rolls_back_the_deactivation(
    client, supervisor, employee, world
):
    from unittest.mock import patch

    client.force_login(supervisor)
    before = snapshot(employee)

    # Fails while cancelling the emptied session, after the account was set
    # inactive and attendee rows were deleted in the same transaction.
    with patch.object(TrainingSession, "save", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            client.post(deactivate_url(employee))

    assert snapshot(employee) == before


@pytest.mark.django_db
def test_the_deactivate_button_shows_only_for_the_supervisors_active_employee(
    client, supervisor, employee
):
    button = f'href="{deactivate_url(employee)}"'

    client.force_login(supervisor)
    assert button in client.get(profile_url(employee)).text

    client.force_login(employee)
    own_profile = client.get(profile_url(employee))
    assert own_profile.status_code == 200
    assert button not in own_profile.text

    employee.is_active = False
    employee.save()
    client.force_login(supervisor)
    assert button not in client.get(profile_url(employee)).text


@pytest.mark.django_db
def test_the_supervisor_keeps_reaching_an_inactive_employees_history(
    client, supervisor, employee, world
):
    client.force_login(supervisor)
    client.post(deactivate_url(employee))

    directory = reverse("employees:list")
    inactive = client.get(directory, {"status": "inactive"})
    assert profile_url(employee) in inactive.text
    assert profile_url(employee) not in client.get(directory).text

    for tab, item in (
        ("coaching", reverse("coaching:detail", args=[world["coaching"].pk])),
        ("goals", reverse("goals:detail", args=[world["goal"].pk])),
        ("sessions", reverse("scheduling:detail", args=[world["past"].pk])),
    ):
        response = client.get(profile_url(employee), {"tab": tab})
        assert response.status_code == 200
        assert item in response.text, tab
    training = client.get(profile_url(employee), {"tab": "training"})
    assert world["assignment"].course.title in training.text


@pytest.mark.django_db
def test_supervisors_have_no_reactivate_action(client, supervisor, employee):
    from django.urls import NoReverseMatch, get_resolver

    with pytest.raises(NoReverseMatch):
        reverse("employees:reactivate", args=[employee.pk])
    patterns = str(get_resolver().reverse_dict.keys())
    assert "reactivate" not in patterns

    employee.is_active = False
    employee.save()
    client.force_login(supervisor)
    client.post(deactivate_url(employee))
    employee.refresh_from_db()
    assert not employee.is_active
