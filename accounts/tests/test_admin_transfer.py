"""Behavior 2 (TDD): a supervisor change saved in Django admin.

Each test submits the real admin change form for the user (the user fields
plus the TeamTrack profile inline), as an administrator does.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from scheduling.models import SessionAttendee, TrainingSession

A = SessionAttendee.Attendance


def hours_from_now(hours):
    return (timezone.now() + timedelta(hours=hours)).replace(second=0, microsecond=0)


def admin_change_data(user, **changes):
    """The admin change form for ``user`` as submitted, with ``changes``.

    Keys starting with ``profile_`` change the profile inline (for example
    ``profile_supervisor``); the rest change the user fields.
    """
    profile = user.profile
    joined = timezone.localtime(user.date_joined)
    data = {
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "date_joined_0": joined.date().isoformat(),
        "date_joined_1": joined.strftime("%H:%M:%S"),
        "profile-TOTAL_FORMS": "1",
        "profile-INITIAL_FORMS": "1",
        "profile-MIN_NUM_FORMS": "0",
        "profile-MAX_NUM_FORMS": "1",
        "profile-0-id": str(profile.pk),
        "profile-0-user": str(user.pk),
        "profile-0-role": profile.role,
        "profile-0-supervisor": str(profile.supervisor_id or ""),
        "profile-0-employee_id": profile.employee_id,
        "profile-0-job_title": profile.job_title,
        "profile-0-department": profile.department,
        "profile-0-hire_date": (
            profile.hire_date.isoformat() if profile.hire_date else ""
        ),
        "_save": "Save",
    }
    flags = {
        "is_active": user.is_active,
        "is_staff": user.is_staff,
        "profile-0-must_change_password": profile.must_change_password,
    }
    for key, value in changes.items():
        name = key.replace("profile_", "profile-0-", 1)
        if isinstance(value, bool):
            flags[name] = value
        else:
            data[name] = value
    # Unchecked checkboxes are simply absent from a real submission.
    data.update({name: "on" for name, checked in flags.items() if checked})
    return data


def save_in_admin(client, site_admin, user, **changes):
    client.force_login(site_admin)
    response = client.post(
        reverse("admin:auth_user_change", args=[user.pk]),
        admin_change_data(user, **changes),
    )
    # A redirect means admin accepted the form; a 200 would be form errors.
    assert response.status_code == 302, response.context["adminform"].form.errors
    return response


def attendee_ids(session):
    return set(session.attendees.values_list("employee_id", flat=True))


@pytest.mark.django_db
def test_supervisor_change_in_admin_cleans_up_previous_supervisors_future_sessions(
    client, site_admin, supervisor, other_supervisor, employee, teammate, sessions
):
    save_in_admin(
        client, site_admin, employee, profile_supervisor=str(other_supervisor.pk)
    )

    employee.profile.refresh_from_db()
    assert employee.profile.supervisor == other_supervisor

    # Removed from the previous supervisor's future group session, which
    # keeps the teammate and stays scheduled.
    group = TrainingSession.objects.get(pk=sessions["future_group"].pk)
    assert attendee_ids(group) == {teammate.pk}
    assert group.status == TrainingSession.Status.SCHEDULED

    # The future session the transfer emptied is cancelled and kept.
    individual = TrainingSession.objects.get(pk=sessions["future_individual"].pk)
    assert attendee_ids(individual) == set()
    assert individual.status == TrainingSession.Status.CANCELLED
    assert individual.cancelled_at is not None

    # Another supervisor's session is outside this transfer's cleanup.
    other = TrainingSession.objects.get(pk=sessions["other_owner"].pk)
    assert attendee_ids(other) == {employee.pk}
    assert other.status == TrainingSession.Status.SCHEDULED

    # History stays: the past session and both attendance records.
    past = sessions["past"]
    assert past.attendees.get(employee=employee).attendance == A.ATTENDED
    assert past.attendees.get(employee=teammate).attendance == A.ABSENT
    assert past.supervisor == supervisor


@pytest.mark.django_db
def test_after_admin_transfer_access_follows_the_new_supervisor(
    client, site_admin, supervisor, other_supervisor, employee, sessions
):
    save_in_admin(
        client, site_admin, employee, profile_supervisor=str(other_supervisor.pk)
    )
    past = sessions["past"]
    profile_url = reverse("employees:detail", args=[employee.pk])
    past_url = reverse("scheduling:detail", args=[past.pk])

    # The previous supervisor loses the employee and their records...
    client.force_login(supervisor)
    assert client.get(profile_url).status_code == 404
    for tab in ("coaching", "training", "goals", "sessions"):
        assert client.get(profile_url, {"tab": tab}).status_code == 404
    # ...but keeps the session they ran, with every attendance status.
    owner_view = client.get(past_url)
    assert owner_view.status_code == 200
    assert "Attended" in owner_view.text and "Absent" in owner_view.text

    # The new supervisor reaches the employee and their session history...
    client.force_login(other_supervisor)
    assert client.get(profile_url).status_code == 200
    tab = client.get(profile_url, {"tab": "sessions"})
    assert "Past huddle" in tab.text
    # ...sees only their own employee's status on another supervisor's
    # session, never the teammate's...
    new_view = client.get(past_url)
    assert new_view.status_code == 200
    assert "Attended" in new_view.text
    assert "Absent" not in new_view.text
    # ...and gets no management authority over it.
    for name in ("edit", "cancel", "attendance"):
        url = reverse(f"scheduling:{name}", args=[past.pk])
        assert url not in new_view.text
        assert client.get(url).status_code == 403
        assert client.post(url).status_code == 403
