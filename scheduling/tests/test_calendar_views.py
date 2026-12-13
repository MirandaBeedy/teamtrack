"""Calendar views: filters, scoping, privacy, actions and the Month grid."""

from datetime import date, datetime, time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import has_vary_header

from accounts.models import Profile
from conftest import make_session, make_user
from scheduling.models import SessionAttendee

AGENDA = reverse("calendar:agenda")
NEW = reverse("scheduling:new")
A = SessionAttendee.Attendance


def central(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def book(supervisor, attendees, day, hour, **fields):
    start = central(day, hour)
    return make_session(
        supervisor, attendees, start, start + timedelta(hours=1), **fields
    )


def in_days(n):
    return timezone.localdate() + timedelta(days=n)


def month_url(day):
    return reverse("calendar:month", args=[day.year, day.month])


def agenda_titles(response):
    return [s.title for day in response.context["days"] for s in day.sessions]


@pytest.fixture
def teammate(supervisor):
    return make_user(
        "emp-teammate",
        Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        first_name="Terry",
        last_name="Teammate",
    )


# --- htmx on the Month view ----------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("headers", "full_page"),
    [
        ({}, True),
        ({"HX-Request": "true"}, False),
        ({"HX-Request": "true", "HX-History-Restore-Request": "true"}, True),
    ],
)
def test_the_month_view_follows_the_same_htmx_rule(
    client, supervisor, headers, full_page
):
    client.force_login(supervisor)

    response = client.get(month_url(timezone.localdate()), headers=headers)

    assert ("<html" in response.content.decode()) is full_page
    assert 'data-view="month"' in response.content.decode()
    assert has_vary_header(response, "HX-Request")
    assert has_vary_header(response, "HX-History-Restore-Request")


@pytest.mark.django_db
def test_calendar_links_work_with_and_without_javascript(client, supervisor):
    """Each navigation link has a real href and the same hx-get URL, and the
    page pushes each URL into history."""
    client.force_login(supervisor)

    html = client.get(AGENDA).content.decode()

    assert 'hx-push-url="true"' in html
    month = month_url(timezone.localdate())
    assert f'href="{month}" hx-get="{month}"' in html


# --- Filters ---------------------------------------------------------------


@pytest.fixture
def mixed_sessions(supervisor, employee, teammate):
    book(supervisor, [employee], in_days(1), 9, title="Solo")
    book(supervisor, [employee, teammate], in_days(1), 11, title="Together")
    book(supervisor, [teammate], in_days(2), 9, title="Off", status="cancelled")


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ({}, ["Solo", "Together"]),
        ({"type": "individual"}, ["Solo"]),
        ({"type": "group"}, ["Together"]),
        ({"cancelled": "1"}, ["Solo", "Together", "Off"]),
        ({"type": "individual", "cancelled": "1"}, ["Solo", "Off"]),
        ({"type": "nonsense"}, ["Solo", "Together"]),
    ],
)
def test_type_filter_and_show_cancelled(
    client, supervisor, mixed_sessions, query, expected
):
    client.force_login(supervisor)

    assert agenda_titles(client.get(AGENDA, query)) == expected


@pytest.mark.django_db
def test_filter_links_keep_the_other_query_parameters(client, supervisor):
    client.force_login(supervisor)
    start = in_days(4).isoformat()

    html = client.get(AGENDA, {"start": start, "cancelled": "1"}).content.decode()

    assert f'href="{AGENDA}?start={start}&amp;cancelled=1&amp;type=group"' in html
    assert f'href="{AGENDA}?start={start}"' in html  # turning Show cancelled off


@pytest.mark.django_db
def test_an_unreadable_start_date_falls_back_to_today(client, supervisor):
    client.force_login(supervisor)

    response = client.get(AGENDA, {"start": "2026-02-30"})

    assert response.context["days"][0].date == timezone.localdate()


@pytest.mark.django_db
def test_cancelled_sessions_are_crossed_out_and_labeled(
    client, supervisor, mixed_sessions
):
    client.force_login(supervisor)

    agenda = client.get(AGENDA, {"cancelled": "1"}).content.decode()
    month = client.get(month_url(in_days(2))).content.decode()

    for html in (agenda, month):
        assert "line-through" in html
        assert ">Cancelled</span>" in html


# --- Compact month calendar ------------------------------------------------


@pytest.mark.django_db
def test_compact_calendar_dates_move_the_agenda_and_never_open_the_form(
    client, supervisor
):
    client.force_login(supervisor)
    later = in_days(40)

    response = client.get(AGENDA, {"month": later.strftime("%Y-%m")})
    html = response.content.decode()
    calendar_html = html.split("data-mini-calendar", 1)[1].split("data-week-stats")[0]

    assert response.context["mini_month"] == later.replace(day=1)
    assert f'href="{AGENDA}?start={later.isoformat()}"' in calendar_html
    assert NEW not in calendar_html


@pytest.mark.django_db
def test_compact_calendar_marks_busy_days(client, supervisor, employee):
    busy = in_days(3)
    for hour in (9, 11, 13):
        book(supervisor, [employee], busy, hour)
    client.force_login(supervisor)

    response = client.get(AGENDA)

    days = [day for week in response.context["mini_weeks"] for day in week]
    assert [day.date for day in days if day.is_busy] == [busy]
    assert "data-busy-marker" in response.content.decode()


# --- Scoping and privacy ---------------------------------------------------


@pytest.mark.django_db
def test_supervisors_see_only_sessions_in_their_scope(
    client, supervisor, other_supervisor, employee
):
    outsider = make_user("outsider", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    book(supervisor, [employee], in_days(1), 9, title="Mine")
    book(other_supervisor, [outsider], in_days(1), 11, title="Theirs")
    client.force_login(supervisor)

    assert agenda_titles(client.get(AGENDA)) == ["Mine"]
    month = client.get(month_url(in_days(1))).content.decode()
    assert "Mine" in month and "Theirs" not in month


@pytest.mark.django_db
def test_employees_see_only_the_sessions_they_attend(
    client, supervisor, employee, teammate
):
    book(supervisor, [employee], in_days(1), 9, title="Mine")
    book(supervisor, [teammate], in_days(1), 11, title="Teammate's")
    client.force_login(employee)

    assert agenda_titles(client.get(AGENDA)) == ["Mine"]
    month = client.get(month_url(in_days(1))).content.decode()
    assert "Mine" in month and "Teammate&#x27;s" not in month


@pytest.mark.django_db
def test_employees_see_only_their_own_attendance_and_no_actions(
    client, supervisor, employee, teammate
):
    session = book(supervisor, [employee, teammate], in_days(-2), 9, title="Past")
    session.attendees.filter(employee=employee).update(attendance=A.ATTENDED)
    session.attendees.filter(employee=teammate).update(attendance=A.ABSENT)
    book(supervisor, [employee], in_days(2), 9, title="Future")
    client.force_login(employee)

    html = client.get(AGENDA, {"start": in_days(-2).isoformat()}).content.decode()

    assert "Terry Teammate" in html  # names are shown
    assert ">Attended</span>" in html  # their own status
    assert ">Absent</span>" not in html  # never anyone else's
    assert reverse("scheduling:attendance", args=[session.pk]) not in html
    assert "/edit/" not in html and "/cancel/" not in html
    assert "data-schedule-link" not in html
    month = client.get(month_url(in_days(2))).content.decode()
    assert "data-schedule-link" not in month and NEW not in month


@pytest.mark.django_db
def test_the_owner_sees_every_status_and_the_allowed_actions(
    client, supervisor, employee, teammate
):
    ended = book(supervisor, [employee, teammate], in_days(-2), 9, title="Ended")
    ended.attendees.filter(employee=teammate).update(attendance=A.ABSENT)
    upcoming = book(supervisor, [employee], in_days(2), 9, title="Upcoming")
    client.force_login(supervisor)

    html = client.get(AGENDA, {"start": in_days(-2).isoformat()}).content.decode()

    assert ">Absent</span>" in html and ">Pending</span>" in html
    assert reverse("scheduling:attendance", args=[ended.pk]) in html
    assert reverse("scheduling:edit", args=[ended.pk]) not in html
    assert reverse("scheduling:edit", args=[upcoming.pk]) in html
    assert reverse("scheduling:cancel", args=[upcoming.pk]) in html
    assert reverse("scheduling:attendance", args=[upcoming.pk]) not in html


@pytest.mark.django_db
def test_expanded_details_show_type_course_time_and_location(
    client, supervisor, employee
):
    from conftest import make_course

    course = make_course(supervisor, title="De-escalation Basics")
    book(supervisor, [employee], in_days(1), 14, course=course, location="Room 9")
    client.force_login(supervisor)

    html = client.get(AGENDA).content.decode()

    assert "<details>" in html
    assert "De-escalation Basics" in html
    assert "2:00 PM – 3:00 PM (Central)" in html
    assert "Room 9" in html
    assert "Individual" in html


@pytest.mark.django_db
def test_anonymous_users_are_sent_to_login(client):
    for url in (AGENDA, month_url(timezone.localdate())):
        response = client.get(url)
        assert response.status_code == 302
        assert reverse("accounts:login") in response.url


@pytest.mark.django_db
def test_a_user_without_a_profile_gets_403(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("noprofile", password="x"))

    assert client.get(AGENDA).status_code == 403
    assert client.get(month_url(timezone.localdate())).status_code == 403


# --- Scheduling from the calendar ------------------------------------------


@pytest.mark.django_db
def test_schedule_links_appear_on_today_and_future_days_only(client, supervisor):
    client.force_login(supervisor)
    yesterday, today, tomorrow = in_days(-1), in_days(0), in_days(1)

    agenda = client.get(AGENDA, {"start": yesterday.isoformat()}).content.decode()

    assert f"{NEW}?date={yesterday.isoformat()}" not in agenda
    assert f"{NEW}?date={today.isoformat()}" in agenda
    assert f"{NEW}?date={tomorrow.isoformat()}" in agenda


@pytest.mark.django_db
def test_month_view_links_future_dates_to_the_prefilled_form(client, supervisor):
    client.force_login(supervisor)
    today = timezone.localdate()
    html = client.get(month_url(today)).content.decode()

    assert f"{NEW}?date={today.isoformat()}" in html
    if today.day > 1:
        assert f"{NEW}?date={today.replace(day=1).isoformat()}" not in html
    next_month = (today.replace(day=28) + timedelta(days=7)).replace(day=1)
    later = client.get(month_url(next_month)).content.decode()
    assert f"{NEW}?date={next_month.isoformat()}" in later


# --- Month grid ------------------------------------------------------------


@pytest.mark.django_db
def test_a_month_cell_shows_three_sessions_then_more(client, supervisor, employee):
    day = in_days(5)
    for hour in (8, 10, 12, 14):
        book(supervisor, [employee], day, hour, title=f"At {hour}")
    book(supervisor, [employee], day, 16, title="At 16", status="cancelled")
    client.force_login(supervisor)

    response = client.get(month_url(day))

    cell = next(d for week in response.context["weeks"] for d in week if d.date == day)
    assert [s.title for s in cell.shown] == ["At 8", "At 10", "At 12"]
    assert cell.more_count == 2
    assert cell.is_busy is True
    html = response.content.decode()
    assert f'href="{AGENDA}?start={day.isoformat()}&amp;cancelled=1"' in html
    assert "+2 more" in html


@pytest.mark.django_db
def test_month_grid_starts_on_sunday_and_covers_the_month(client, supervisor):
    client.force_login(supervisor)

    weeks = client.get(reverse("calendar:month", args=[2027, 2])).context["weeks"]

    days = [day for week in weeks for day in week]
    assert all(len(week) == 7 for week in weeks)
    assert days[0].date.weekday() == 6  # Sunday
    in_month = [day.date for day in days if day.in_month]
    assert in_month[0] == date(2027, 2, 1) and in_month[-1] == date(2027, 2, 28)


@pytest.mark.django_db
def test_month_navigation_crosses_years(client, supervisor):
    client.force_login(supervisor)

    html = client.get(reverse("calendar:month", args=[2027, 1])).content.decode()

    assert reverse("calendar:month", args=[2026, 12]) in html
    assert reverse("calendar:month", args=[2027, 2]) in html


@pytest.mark.django_db
@pytest.mark.parametrize(("year", "month"), [(2027, 13), (2027, 0), (10000, 1)])
def test_an_impossible_month_is_404(client, supervisor, year, month):
    client.force_login(supervisor)

    assert client.get(f"/calendar/month/{year}/{month}/").status_code == 404


@pytest.mark.django_db
def test_the_calendar_shows_sessions_only(client, supervisor, employee):
    """Training deadlines and goal targets belong on the dashboards."""
    from conftest import make_assignment, make_course, make_goal

    make_assignment(employee, make_course(supervisor), supervisor, due_date=in_days(3))
    make_goal(employee, supervisor, target_date=in_days(3), title="Goal X")
    client.force_login(supervisor)

    html = client.get(AGENDA).content.decode()
    month = client.get(month_url(in_days(3))).content.decode()

    for page in (html, month):
        assert "Handling Escalations" not in page and "Goal X" not in page


# --- The plain session pages stay ------------------------------------------


@pytest.mark.django_db
def test_the_session_list_and_navigation_link_to_each_other(client, supervisor):
    client.force_login(supervisor)

    session_list = client.get(reverse("scheduling:list"))
    agenda = client.get(AGENDA).content.decode()

    assert session_list.status_code == 200
    assert f'href="{AGENDA}"' in session_list.content.decode()
    assert f'href="{reverse("scheduling:list")}"' in agenda
