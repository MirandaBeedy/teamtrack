"""Date logic for the calendar views. Never stored, always calculated.

Sessions belong to the Central (``TIME_ZONE``) day they start on. Busy days
and statistics always count every active session in scope; the Agenda's
type and Show cancelled filters only change which sessions are listed.
"""

import calendar as pycalendar
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db.models import Prefetch
from django.utils import timezone

from . import visibility
from .models import SessionAttendee

# A day with this many active (non-cancelled) sessions is busy. The only place
# the threshold is defined.
BUSY_DAY_THRESHOLD = 3

AGENDA_DAYS = 14

# Sessions listed in a Month view cell before "+N more".
MONTH_CELL_LIMIT = 3

SESSION_TYPES = {"all": "All", "individual": "Individual", "group": "Group"}

# Weeks start on Sunday, as on a US wall calendar.
_month_calendar = pycalendar.Calendar(firstweekday=pycalendar.SUNDAY)


@dataclass
class CalendarDay:
    date: date
    sessions: list = field(default_factory=list)
    is_busy: bool = False
    active_count: int = 0
    total_count: int = 0

    @property
    def is_today(self):
        return self.date == timezone.localdate()

    @property
    def is_past(self):
        return self.date < timezone.localdate()


def day_start(day):
    """Midnight Central at the start of ``day``, as an aware datetime."""
    return timezone.make_aware(datetime.combine(day, time.min))


def sessions_between(sessions, first, last):
    """``sessions`` starting on Central days ``first`` through ``last``."""
    return sessions.filter(
        start__gte=day_start(first), start__lt=day_start(last + timedelta(days=1))
    ).order_by("start", "pk")


def with_calendar_details(sessions):
    """Attendee counts (for the type) and attendees with their profiles
    (for the attendance-privacy rule), loaded in a fixed number of queries."""
    return (
        sessions.with_attendee_count()
        .select_related("supervisor", "course")
        .prefetch_related(
            Prefetch(
                "attendees",
                queryset=SessionAttendee.objects.select_related(
                    "employee", "employee__profile"
                ),
            )
        )
    )


def build_days(sessions, first, last):
    """One ``CalendarDay`` per date from ``first`` to ``last``, inclusive.

    Each day holds every session in scope that starts that day, cancelled
    ones included.
    """
    grouped = defaultdict(list)
    for session in sessions_between(with_calendar_details(sessions), first, last):
        grouped[timezone.localtime(session.start).date()].append(session)
    days = []
    day = first
    while day <= last:
        on_day = grouped[day]
        active = sum(1 for session in on_day if not session.is_cancelled)
        days.append(
            CalendarDay(
                day,
                on_day,
                is_busy=active >= BUSY_DAY_THRESHOLD,
                active_count=active,
                total_count=len(on_day),
            )
        )
        day += timedelta(days=1)
    return days


def matches_filters(session, session_type, show_cancelled):
    if session.is_cancelled and not show_cancelled:
        return False
    if session_type == "individual":
        return not session.is_group
    if session_type == "group":
        return session.is_group
    return True


def agenda_days(sessions, start, session_type="all", show_cancelled=False):
    """The Agenda: ``start`` and the following 13 days.

    Busy is decided before filtering, so the filters never change it.
    """
    days = build_days(sessions, start, start + timedelta(days=AGENDA_DAYS - 1))
    for day in days:
        day.sessions = [
            s for s in day.sessions if matches_filters(s, session_type, show_cancelled)
        ]
    return days


def month_weeks(sessions, year, month):
    """The weeks (Sunday to Saturday) covering a month, as ``CalendarDay`` rows.

    Days outside the month are included to fill the grid; ``in_month`` marks
    them. Each day also gets ``shown`` (the first ``MONTH_CELL_LIMIT``
    sessions) and ``more_count``.
    """
    weeks = _month_calendar.monthdatescalendar(year, month)
    days = build_days(sessions, weeks[0][0], weeks[-1][-1])
    for day in days:
        day.in_month = day.date.month == month
        day.shown = day.sessions[:MONTH_CELL_LIMIT]
        day.more_count = max(0, len(day.sessions) - MONTH_CELL_LIMIT)
    return [days[i : i + 7] for i in range(0, len(days), 7)]


def shift_month(year, month, delta):
    """(year, month) moved by ``delta`` months, or None outside years 1–9999."""
    index = year * 12 + (month - 1) + delta
    new_year, new_month = divmod(index, 12)
    if not 1 <= new_year <= 9999:
        return None
    return new_year, new_month + 1


def decorate_for(sessions, user):
    """Add display flags to sessions from the shared scheduling rules.

    ``attendee_rows`` hides other attendees' statuses as the visibility rule
    says, and the action flags match the session detail page. They decide
    display only: the views and services refuse forbidden actions anyway.
    """
    for session in sessions:
        owner = visibility.is_owner(session, user)
        session.attendee_rows = [
            visibility.AttendeeRow(
                attendee, visibility.can_see_status(session, attendee.employee, user)
            )
            for attendee in session.attendees.all()
        ]
        session.is_owner = owner
        session.can_edit = (
            owner and not session.is_cancelled and not session.has_started
        )
        session.can_record_attendance = (
            owner and not session.is_cancelled and session.has_ended
        )
    return sessions


@dataclass
class WeekStats:
    active: int = 0
    group: int = 0
    individual: int = 0
    cancelled: int = 0
    busiest_day: date | None = None
    busiest_count: int = 0


def week_stats(sessions, today):
    """Statistics for today and the following days, ``DUE_SOON_DAYS`` in all.

    Ignores the Agenda's start date and filters: always the coming week.
    """
    last = today + timedelta(days=settings.DUE_SOON_DAYS - 1)
    stats = WeekStats()
    per_day = defaultdict(int)
    for session in sessions_between(sessions.with_attendee_count(), today, last):
        if session.is_cancelled:
            stats.cancelled += 1
            continue
        stats.active += 1
        if session.is_group:
            stats.group += 1
        else:
            stats.individual += 1
        per_day[timezone.localtime(session.start).date()] += 1
    if per_day:
        # Earliest day wins a tie.
        stats.busiest_day = min(per_day, key=lambda day: (-per_day[day], day))
        stats.busiest_count = per_day[stats.busiest_day]
    return stats
