"""Deactivation, transfer and reactivation saved through Django admin.

Every test submits the real admin change form (see ``save_in_admin``).
"""

from unittest.mock import patch

import pytest
from django.test import Client
from django.urls import reverse

from accounts.tests.test_admin_transfer import (
    admin_change_data,
    attendee_ids,
    hours_from_now,
    save_in_admin,
)
from accounts.tests.test_deactivation import snapshot
from conftest import (
    make_assignment,
    make_coaching_record,
    make_course,
    make_goal,
)
from goals.models import GoalUpdate
from scheduling import services as scheduling_services
from scheduling.models import SessionAttendee, TrainingSession

A = SessionAttendee.Attendance


def session_state():
    return (
        list(TrainingSession.objects.order_by("pk").values()),
        list(SessionAttendee.objects.order_by("pk").values()),
    )


def password_of(user):
    return f"{user.username}-pass-123"


@pytest.mark.django_db
def test_unrelated_admin_edits_trigger_no_cleanup(
    client, site_admin, employee, sessions
):
    before = session_state()

    # Same supervisor, a different job title and name.
    save_in_admin(
        client,
        site_admin,
        employee,
        first_name="Renamed",
        profile_job_title="Senior Analyst",
    )

    employee.refresh_from_db()
    assert employee.first_name == "Renamed"
    assert employee.profile.job_title == "Senior Analyst"
    assert session_state() == before


@pytest.mark.django_db
def test_admin_deactivation_removes_the_employee_from_every_future_session(
    client, site_admin, supervisor, third_supervisor, employee, teammate, sessions
):
    save_in_admin(client, site_admin, employee, is_active=False)

    employee.refresh_from_db()
    assert not employee.is_active
    # Every owner's future sessions, not just the current supervisor's.
    assert attendee_ids(sessions["future_group"]) == {teammate.pk}
    for name in ("future_individual", "other_owner"):
        session = TrainingSession.objects.get(pk=sessions[name].pk)
        assert attendee_ids(session) == set()
        assert session.status == TrainingSession.Status.CANCELLED
        assert session.cancelled_at is not None
    # History and ownership are intact.
    past = TrainingSession.objects.get(pk=sessions["past"].pk)
    assert past.supervisor == supervisor
    assert past.attendees.get(employee=employee).attendance == A.ATTENDED
    assert past.attendees.get(employee=teammate).attendance == A.ABSENT
    assert (
        TrainingSession.objects.get(pk=sessions["other_owner"].pk).supervisor
        == third_supervisor
    )
    # The employee can no longer sign in.
    assert not Client().login(
        username=employee.username, password=password_of(employee)
    )


@pytest.mark.django_db
def test_transfer_and_deactivation_saved_together_clean_up_everywhere(
    client, site_admin, other_supervisor, employee, teammate, sessions
):
    save_in_admin(
        client,
        site_admin,
        employee,
        is_active=False,
        profile_supervisor=str(other_supervisor.pk),
    )

    employee.refresh_from_db()
    assert not employee.is_active
    assert employee.profile.supervisor == other_supervisor
    # Deactivation's cleanup covers every owner, including sup-gamma, whose
    # session a transfer alone would have left alone.
    assert attendee_ids(sessions["future_group"]) == {teammate.pk}
    assert attendee_ids(sessions["future_individual"]) == set()
    assert attendee_ids(sessions["other_owner"]) == set()
    assert attendee_ids(sessions["past"]) == {employee.pk, teammate.pk}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"is_active": False}, id="deactivation"),
        pytest.param({"profile_supervisor": "other"}, id="transfer"),
        pytest.param(
            {"is_active": False, "profile_supervisor": "other"}, id="both-together"
        ),
    ],
)
def test_admin_changes_roll_back_when_the_cleanup_fails(
    client, site_admin, supervisor, other_supervisor, employee, sessions, changes
):
    if changes.get("profile_supervisor") == "other":
        changes = {**changes, "profile_supervisor": str(other_supervisor.pk)}
    before = session_state()
    client.force_login(site_admin)

    with patch.object(TrainingSession, "save", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            client.post(
                reverse("admin:auth_user_change", args=[employee.pk]),
                admin_change_data(employee, **changes),
            )

    employee.refresh_from_db()
    employee.profile.refresh_from_db()
    assert employee.is_active
    assert employee.profile.supervisor == supervisor
    assert session_state() == before


@pytest.mark.django_db
def test_reactivation_in_admin_restores_sign_in_but_not_bookings(
    client, site_admin, supervisor, employee, teammate, sessions
):
    make_coaching_record(employee, supervisor, acknowledged=True)
    make_assignment(employee, make_course(supervisor), supervisor)
    goal = make_goal(employee, supervisor)
    GoalUpdate.objects.create(goal=goal, author=employee, text="Started.", percent=10)

    save_in_admin(client, site_admin, employee, is_active=False)
    employee.refresh_from_db()
    deactivated = snapshot(employee)

    save_in_admin(client, site_admin, employee, is_active=True)

    employee.refresh_from_db()
    assert employee.is_active
    assert Client().login(username=employee.username, password=password_of(employee))
    # Reactivation changed nothing else: no booking restored, no cancelled
    # session reopened, every development record and attendance as it was.
    reactivated = snapshot(employee)
    assert reactivated.pop("is_active") and not deactivated.pop("is_active")
    assert reactivated == deactivated
    individual = TrainingSession.objects.get(pk=sessions["future_individual"].pk)
    assert individual.status == TrainingSession.Status.CANCELLED
    assert attendee_ids(sessions["future_group"]) == {teammate.pk}

    # They can be booked into new sessions again.
    new_session = scheduling_services.create_session(
        supervisor,
        title="Welcome back",
        start=hours_from_now(120),
        end=hours_from_now(121),
        location="Room 1",
        attendees=[employee],
    )
    assert attendee_ids(new_session) == {employee.pk}


@pytest.mark.django_db
def test_reactivation_keeps_the_temporary_password_requirement(
    client, site_admin, employee
):
    profile = employee.profile
    profile.must_change_password = True
    profile.save()
    save_in_admin(client, site_admin, employee, is_active=False)
    employee.refresh_from_db()
    save_in_admin(client, site_admin, employee, is_active=True)

    employee_client = Client()
    assert employee_client.login(
        username=employee.username, password=password_of(employee)
    )
    response = employee_client.get(reverse("dashboard:home"))
    assert response.status_code == 302
    assert response.url == reverse("accounts:password_change")


@pytest.mark.django_db
def test_an_existing_sign_in_stays_ended_after_reactivation(
    client, site_admin, employee
):
    """Revised in Phase 8 for an approved security requirement.

    This test first recorded Django's default: deactivation only blocks a
    session, so the old sign-in worked again after reactivation. The
    approved requirement is that deactivation ends the employee's sessions
    for good, so the expectation after reactivation changed from 200 to a
    redirect to sign-in. The check while inactive is unchanged.
    """
    old_browser = Client()
    old_browser.force_login(employee)

    save_in_admin(client, site_admin, employee, is_active=False)
    response = old_browser.get(reverse("dashboard:home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))

    employee.refresh_from_db()
    save_in_admin(client, site_admin, employee, is_active=True)
    response = old_browser.get(reverse("dashboard:home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))
