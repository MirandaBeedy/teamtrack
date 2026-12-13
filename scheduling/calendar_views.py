"""The calendar: Agenda (default) and Month views of uptraining sessions.

Both views use the same scoping as the session list and detail pages, and
the shared attendance-privacy and action rules in ``visibility``. Every URL
returns a full page; htmx requests get just the calendar content
(``accounts.htmx.wants_partial``), and every response varies on both htmx
headers so Back, refresh and bookmarks always get a full page.
"""

from datetime import date, timedelta

from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.vary import vary_on_headers

from accounts.htmx import HTMX_VARY_HEADERS, wants_partial
from accounts.mixins import ProfileRequiredMixin
from accounts.models import Profile

from . import calendar
from .models import TrainingSession


def parse_date(value):
    """A YYYY-MM-DD query value, or None if it's missing or unreadable."""
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


def parse_month(value):
    """A YYYY-MM query value as (year, month), or None."""
    parsed = parse_date(f"{value}-01") if value else None
    return (parsed.year, parsed.month) if parsed else None


@method_decorator(vary_on_headers(*HTMX_VARY_HEADERS), name="dispatch")
class CalendarView(ProfileRequiredMixin, View):
    """Base for the calendar views: a partial for htmx, otherwise a full page."""

    partial_template = None
    page_template = "scheduling/calendar/page.html"

    def get_sessions(self):
        return TrainingSession.objects.visible_to(self.request.user)

    def render_calendar(self, context):
        context = {
            "partial_template": self.partial_template,
            "today": timezone.localdate(),
            "can_schedule": self.request.profile.role == Profile.Role.SUPERVISOR,
            **context,
        }
        template = (
            self.partial_template if wants_partial(self.request) else self.page_template
        )
        return render(self.request, template, context)


class AgendaView(CalendarView):
    """``start`` and the following 13 days, with a compact month calendar.

    Query parameters: ``start`` (YYYY-MM-DD, default today), ``type`` (all,
    individual or group), ``cancelled=1`` to show cancelled sessions, and
    ``month`` (YYYY-MM) for the compact calendar, which defaults to the start
    date's month. Unreadable values fall back to the defaults.
    """

    partial_template = "scheduling/calendar/_agenda.html"

    def get(self, request, *args, **kwargs):
        today = timezone.localdate()
        params = request.GET
        start = parse_date(params.get("start")) or today
        session_type = params.get("type")
        if session_type not in calendar.SESSION_TYPES:
            session_type = "all"
        show_cancelled = params.get("cancelled") == "1"
        year, month = parse_month(params.get("month")) or (start.year, start.month)

        sessions = self.get_sessions()
        days = calendar.agenda_days(sessions, start, session_type, show_cancelled)
        for day in days:
            calendar.decorate_for(day.sessions, request.user)
        previous_month = calendar.shift_month(year, month, -1)
        next_month = calendar.shift_month(year, month, 1)
        return self.render_calendar(
            {
                "agenda_tab_url": request.get_full_path(),
                "month_tab_url": reverse(
                    "calendar:month", args=[start.year, start.month]
                ),
                "start": start,
                "end": start + timedelta(days=calendar.AGENDA_DAYS - 1),
                "days": days,
                "stats": calendar.week_stats(sessions, today),
                "stats_end": today + timedelta(days=settings.DUE_SOON_DAYS - 1),
                "type": session_type,
                "type_options": calendar.SESSION_TYPES.items(),
                "show_cancelled": show_cancelled,
                "mini_month": date(year, month, 1),
                "mini_weeks": calendar.month_weeks(sessions, year, month),
                "previous_month": "{:04d}-{:02d}".format(*previous_month)
                if previous_month
                else None,
                "next_month": "{:04d}-{:02d}".format(*next_month)
                if next_month
                else None,
            }
        )


class MonthView(CalendarView):
    """A full month grid: up to three sessions a day, then "+N more"."""

    partial_template = "scheduling/calendar/_month.html"

    def get(self, request, year, month, *args, **kwargs):
        if not (1 <= month <= 12 and 1 <= year <= 9999):
            raise Http404("No such month.")
        weeks = calendar.month_weeks(self.get_sessions(), year, month)
        for week in weeks:
            for day in week:
                calendar.decorate_for(day.shown, request.user)
        today = timezone.localdate()
        first = date(year, month, 1)
        # The Agenda tab keeps the place: today in the current month,
        # otherwise the month's first day.
        agenda_start = today if (today.year, today.month) == (year, month) else first
        return self.render_calendar(
            {
                "agenda_tab_url": reverse("calendar:agenda")
                + f"?start={agenda_start.isoformat()}",
                "month_tab_url": request.get_full_path(),
                "month": first,
                "weeks": weeks,
                "previous_month": calendar.shift_month(year, month, -1),
                "next_month": calendar.shift_month(year, month, 1),
                "agenda_start": agenda_start,
                "weekdays": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            }
        )
