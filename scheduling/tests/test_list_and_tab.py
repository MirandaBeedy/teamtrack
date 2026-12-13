"""Session list and profile tab: types and counts are for the whole session."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling.models import TrainingSession


@pytest.mark.django_db
def test_the_profile_tab_shows_a_group_session_as_group(client, supervisor, employee):
    second = make_user("emp-second", Profile.Role.EMPLOYEE, supervisor=supervisor)
    start = timezone.now() + timedelta(days=2)
    make_session(supervisor, [employee, second], start, start + timedelta(hours=1))
    client.force_login(supervisor)

    html = client.get(
        reverse("employees:detail", args=[employee.pk]) + "?tab=sessions"
    ).content.decode()

    assert ">Group</span>" in html
    assert ">Individual</span>" not in html


# --- List filters, pagination and scoping --------------------------------

LIST = reverse("scheduling:list")


def titles(response):
    return [session.title for session in response.context["sessions"]]


@pytest.fixture
def timeline(supervisor, employee):
    """Upcoming individual, upcoming group, past, and cancelled sessions."""
    second = make_user("emp-second", Profile.Role.EMPLOYEE, supervisor=supervisor)
    now = timezone.now()
    make_session(
        supervisor,
        [employee],
        now + timedelta(days=1),
        now + timedelta(days=1, hours=1),
        title="Upcoming solo",
    )
    make_session(
        supervisor,
        [employee, second],
        now + timedelta(days=2),
        now + timedelta(days=2, hours=1),
        title="Upcoming group",
    )
    make_session(
        supervisor,
        [second],
        now - timedelta(days=2),
        now - timedelta(days=2, hours=-1),
        title="Past solo",
    )
    make_session(
        supervisor,
        [employee],
        now + timedelta(days=3),
        now + timedelta(days=3, hours=1),
        title="Called off",
        status="cancelled",
    )
    return second


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ["Upcoming solo", "Upcoming group"]),
        ("?show=upcoming", ["Upcoming solo", "Upcoming group"]),
        ("?show=past", ["Past solo"]),
        ("?show=cancelled", ["Called off"]),
        ("?show=all", ["Called off", "Upcoming group", "Upcoming solo", "Past solo"]),
        ("?show=upcoming&type=individual", ["Upcoming solo"]),
        ("?show=all&type=group", ["Upcoming group"]),
        ("?show=nonsense&type=nonsense", ["Upcoming solo", "Upcoming group"]),
    ],
)
def test_list_filters(client, supervisor, timeline, query, expected):
    client.force_login(supervisor)

    assert titles(client.get(LIST + query)) == expected


@pytest.mark.django_db
def test_sessions_are_individual_or_group_by_attendee_count(supervisor, timeline):
    sessions = TrainingSession.objects.with_attendee_count()

    assert sessions.get(title="Upcoming solo").type_label == "Individual"
    assert sessions.get(title="Upcoming group").type_label == "Group"
    # Without the annotation the property counts directly.
    assert TrainingSession.objects.get(title="Upcoming group").is_group


@pytest.mark.django_db
def test_the_employee_filter(client, supervisor, employee, timeline):
    client.force_login(supervisor)

    mine = client.get(LIST + f"?show=all&employee={timeline.pk}")

    assert titles(mine) == ["Upcoming group", "Past solo"]
    assert mine.context["employee_filter"] == timeline


@pytest.mark.django_db
def test_a_crafted_out_of_scope_employee_filter_shows_nothing(
    client, supervisor, other_supervisor, timeline
):
    outsider = make_user(
        "outsider",
        Profile.Role.EMPLOYEE,
        supervisor=other_supervisor,
        first_name="Olive",
        last_name="Outsider",
    )
    now = timezone.now()
    make_session(
        other_supervisor,
        [outsider],
        now + timedelta(days=1),
        now + timedelta(days=1, hours=2),
        title="Their session",
    )
    client.force_login(supervisor)

    response = client.get(LIST + f"?show=all&employee={outsider.pk}")

    assert titles(response) == []
    assert response.context["employee_filter"] is None
    assert "Olive" not in response.content.decode()


@pytest.mark.django_db
def test_each_user_sees_only_their_scope(
    client, supervisor, other_supervisor, employee, timeline
):
    other_employee = make_user(
        "emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor
    )
    now = timezone.now()
    theirs = make_session(
        other_supervisor,
        [other_employee],
        now + timedelta(days=1),
        now + timedelta(days=1, hours=1),
        title="Their session",
    )

    client.force_login(supervisor)
    assert "Their session" not in titles(client.get(LIST + "?show=all"))
    assert client.get(reverse("scheduling:detail", args=[theirs.pk])).status_code == 404

    client.force_login(employee)
    assert titles(client.get(LIST + "?show=all")) == [
        "Called off",
        "Upcoming group",
        "Upcoming solo",
    ]
    assert client.get(reverse("scheduling:detail", args=[theirs.pk])).status_code == 404

    # An employee can't read another employee's sessions tab either.
    assert (
        client.get(
            reverse("employees:detail", args=[timeline.pk]) + "?tab=sessions"
        ).status_code
        == 404
    )


@pytest.mark.django_db
def test_the_list_pages_at_25_and_keeps_the_filters(client, supervisor, employee):
    now = timezone.now()
    for index in range(27):
        start = now + timedelta(days=1, hours=index)
        make_session(
            supervisor,
            [employee],
            start,
            start + timedelta(minutes=30),
            title=f"Drill {index:02d}",
        )
    client.force_login(supervisor)

    first = client.get(LIST + "?show=upcoming&type=individual")
    second = client.get(LIST + "?show=upcoming&type=individual&page=2")

    assert len(first.context["sessions"]) == 25
    assert titles(second) == ["Drill 25", "Drill 26"]
    assert "?show=upcoming&amp;type=individual&page=2" in first.content.decode()
    # An out-of-range page shows the last page instead of an error.
    assert titles(client.get(LIST + "?show=upcoming&page=99")) == titles(second)


@pytest.mark.django_db
def test_cancelled_sessions_are_crossed_out_and_labelled(client, supervisor, timeline):
    client.force_login(supervisor)

    html = client.get(LIST + "?show=cancelled").content.decode()

    assert "line-through" in html
    assert ">Cancelled</span>" in html


# --- Meeting links ---------------------------------------------------------


@pytest.mark.parametrize(
    ("location", "is_link"),
    [
        ("https://meet.example.com/abc-123", True),
        ("http://intranet.example.com/room", True),
        ("Room 2B", False),
        ("javascript:alert(1)", False),
        ("ftp://files.example.com/x", False),
        ("https://", False),
        ('https://example.com/" onmouseover="alert(1)', False),
    ],
)
def test_only_http_and_https_links_are_clickable(location, is_link):
    from scheduling.templatetags.scheduling_tags import location_display

    html = str(location_display(location))

    assert ("<a " in html) == is_link
    if is_link:
        assert 'rel="noopener noreferrer"' in html
        assert f'href="{location}"' in html


@pytest.mark.django_db
def test_location_text_is_escaped(client, supervisor, employee):
    start = timezone.now() + timedelta(days=1)
    session = make_session(
        supervisor,
        [employee],
        start,
        start + timedelta(hours=1),
        location='<script>alert("x")</script> Room 5',
    )
    client.force_login(supervisor)

    html = client.get(reverse("scheduling:detail", args=[session.pk])).content.decode()

    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html


# --- Navigation ------------------------------------------------------------


@pytest.mark.django_db
def test_the_navigation_links_to_sessions(client, supervisor, employee):
    """Since Phase 9 the nav item opens the calendar. It stays highlighted on
    the plain session pages, which the calendar links to."""
    calendar_link = f'<a href="{reverse("calendar:agenda")}" class="menu-active"'
    client.force_login(supervisor)
    html = client.get(LIST).content.decode()
    assert calendar_link in html and ">Calendar</a>" in html
    client.force_login(employee)
    html = client.get(LIST).content.decode()
    assert calendar_link in html and ">My calendar</a>" in html
