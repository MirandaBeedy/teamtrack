"""Behavior 3 (TDD): attendance statuses are private.

An employee sees their own status and the other attendees' names, never the
others' statuses. The owning supervisor sees every status. A supervisor who
sees a session only because one of their current employees attends it (for
example after a transfer) sees only their own employees' statuses, and gets
no controls. This holds on the detail page, the list (including its filters
and badges) and the employee profile's Sessions tab.

Each person has a distinct status, so a status word in the HTML (text,
badge, data attribute or form value) shows exactly whose status leaked.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling.models import SessionAttendee

A = SessionAttendee.Attendance


def person(username, first, last, supervisor):
    return make_user(
        username,
        Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        first_name=first,
        last_name=last,
    )


def set_attendance(session, **statuses):
    for username, value in statuses.items():
        session.attendees.filter(employee__username=username).update(attendance=value)


@pytest.fixture
def history(supervisor, other_supervisor):
    """Alice and Blake report to ``supervisor``; Casey has moved to
    ``other_supervisor`` since the sessions were scheduled.

    Quality huddle (ended):  Alice Attended, Blake Excused, Casey Absent
    Monthly review (ended):  Alice Attended, Blake Pending, Casey Attended
    Coaching lab (future):   Alice, Casey
    """
    alice = person("alice", "Alice", "Ames", supervisor)
    blake = person("blake", "Blake", "Bryant", supervisor)
    casey = person("casey", "Casey", "Cole", supervisor)
    now = timezone.now()
    huddle = make_session(
        supervisor,
        [alice, blake, casey],
        now - timedelta(days=2),
        now - timedelta(days=2) + timedelta(hours=1),
        title="Quality huddle",
    )
    set_attendance(huddle, alice=A.ATTENDED, blake=A.EXCUSED, casey=A.ABSENT)
    review = make_session(
        supervisor,
        [alice, blake, casey],
        now - timedelta(days=1),
        now - timedelta(days=1) + timedelta(hours=1),
        title="Monthly review",
    )
    set_attendance(review, alice=A.ATTENDED, blake=A.PENDING, casey=A.ATTENDED)
    lab = make_session(
        supervisor,
        [alice, casey],
        now + timedelta(days=3),
        now + timedelta(days=3, hours=1),
        title="Coaching lab",
    )
    casey.profile.supervisor = other_supervisor
    casey.profile.full_clean()
    casey.profile.save()
    return {
        "alice": alice,
        "blake": blake,
        "casey": casey,
        "huddle": huddle,
        "review": review,
        "lab": lab,
    }


def page(client, user, url):
    client.force_login(user)
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def detail(session):
    return reverse("scheduling:detail", args=[session.pk])


def assert_hidden(html, *words):
    """None of ``words`` appears anywhere in the HTML, in any case."""
    lowered = html.lower()
    for word in words:
        assert word.lower() not in lowered, f"{word!r} leaked"


def controls(session):
    return [
        reverse("scheduling:attendance", args=[session.pk]),
        reverse("scheduling:edit", args=[session.pk]),
        reverse("scheduling:cancel", args=[session.pk]),
    ]


# --- Detail page --------------------------------------------------------


@pytest.mark.django_db
def test_an_employee_sees_names_and_only_their_own_status(client, history):
    html = page(client, history["alice"], detail(history["huddle"]))

    assert "Blake Bryant" in html and "Casey Cole" in html
    assert "Attended" in html  # Alice's own
    assert_hidden(html, "Excused", "Absent")


@pytest.mark.django_db
def test_an_employee_never_sees_another_attendees_pending_status(client, history):
    html = page(client, history["alice"], detail(history["review"]))

    assert "Blake Bryant" in html
    assert_hidden(html, "Pending", "data-needs-attendance")


@pytest.mark.django_db
def test_the_owner_sees_every_status_and_the_attendance_control(
    client, supervisor, history
):
    html = page(client, supervisor, detail(history["huddle"]))

    for status in ("Attended", "Excused", "Absent"):
        assert status in html
    assert reverse("scheduling:attendance", args=[history["huddle"].pk]) in html


@pytest.mark.django_db
def test_a_non_owning_supervisor_sees_only_their_own_employees_statuses(
    client, other_supervisor, history
):
    huddle = page(client, other_supervisor, detail(history["huddle"]))
    review = page(client, other_supervisor, detail(history["review"]))

    assert "Absent" in huddle  # Casey, their current employee
    assert "Alice Ames" in huddle and "Blake Bryant" in huddle
    assert_hidden(huddle, "Excused", "Attended")
    assert "Attended" in review  # Casey again
    assert_hidden(review, "Pending", "data-needs-attendance")


@pytest.mark.django_db
@pytest.mark.parametrize("viewer", ["alice", "other_supervisor"])
@pytest.mark.parametrize("session", ["huddle", "review", "lab"])
def test_only_the_owner_gets_session_controls(
    client, other_supervisor, history, viewer, session
):
    user = other_supervisor if viewer == "other_supervisor" else history[viewer]
    html = page(client, user, detail(history[session]))

    for url in controls(history[session]):
        assert url not in html
    for label in ("Record attendance", "Edit session", "Cancel session"):
        assert label not in html


# --- Session list -------------------------------------------------------


@pytest.mark.django_db
def test_the_employee_list_shows_only_their_own_status(client, history):
    html = page(client, history["alice"], reverse("scheduling:list") + "?show=past")

    assert "Quality huddle" in html and "Monthly review" in html
    assert "Attended" in html
    assert_hidden(
        html,
        "Excused",
        "Absent",
        "Pending",
        "data-needs-attendance",
        "needs_attendance",
    )


@pytest.mark.django_db
def test_an_employee_cannot_infer_pending_statuses_from_the_filter(client, history):
    html = page(
        client, history["alice"], reverse("scheduling:list") + "?show=needs_attendance"
    )

    # Honouring the filter would list only the session where Blake is still
    # Pending. Either both past sessions appear or neither does.
    assert ("Monthly review" in html) == ("Quality huddle" in html)
    assert_hidden(html, "data-needs-attendance")


@pytest.mark.django_db
def test_a_non_owning_supervisor_gets_no_needs_attendance_signal(
    client, other_supervisor, history
):
    url = reverse("scheduling:list")
    past = page(client, other_supervisor, url + "?show=past")
    needs = page(client, other_supervisor, url + "?show=needs_attendance")

    assert "Monthly review" in past  # visible through Casey...
    assert_hidden(past, "data-needs-attendance", "Pending")
    assert "Monthly review" not in needs  # ...but it isn't theirs to record


@pytest.mark.django_db
def test_the_owner_sees_needs_attendance(client, supervisor, history):
    html = page(
        client, supervisor, reverse("scheduling:list") + "?show=needs_attendance"
    )

    assert "Monthly review" in html
    assert "Quality huddle" not in html
    assert "data-needs-attendance" in html


# --- Employee profile Sessions tab --------------------------------------


def sessions_tab(employee):
    return reverse("employees:detail", args=[employee.pk]) + "?tab=sessions"


@pytest.mark.django_db
def test_the_employees_own_sessions_tab_shows_only_their_status(client, history):
    html = page(client, history["alice"], sessions_tab(history["alice"]))

    assert "Quality huddle" in html and "Monthly review" in html
    assert "Attended" in html
    assert_hidden(html, "Excused", "Absent", "Pending", "data-needs-attendance")


@pytest.mark.django_db
def test_a_new_supervisor_sees_the_transferred_employees_history_privately(
    client, other_supervisor, history
):
    html = page(client, other_supervisor, sessions_tab(history["casey"]))

    assert "Quality huddle" in html and "Monthly review" in html
    assert "Absent" in html  # Casey's own status
    assert_hidden(html, "Excused", "Pending", "data-needs-attendance")


@pytest.mark.django_db
def test_the_owner_sees_the_needs_attendance_signal_on_the_profile_tab(
    client, supervisor, history
):
    html = page(client, supervisor, sessions_tab(history["blake"]))

    assert "Excused" in html and "Pending" in html  # Blake's own statuses
    assert "data-needs-attendance" in html
