"""Helpers that prepare sessions for display, applying the privacy rule.

Shared by the session list, the employee profile's Sessions tab and (later)
the calendar and dashboards.
"""

from django.db.models import Count, OuterRef, Prefetch, Q, Subquery

from . import visibility
from .models import SessionAttendee


def with_attendees(sessions):
    """Prefetch attendees with names, for attendee summaries."""
    return sessions.prefetch_related(
        Prefetch(
            "attendees", queryset=SessionAttendee.objects.select_related("employee")
        )
    )


def attendance_of(employee):
    """Annotation: ``employee``'s own attendance on each session."""
    return Subquery(
        SessionAttendee.objects.filter(
            session=OuterRef("pk"), employee=employee
        ).values("attendance")[:1]
    )


def pending_count():
    """Annotation: active attendees still Pending (the "Record attendance"
    badge). Same rule as ``TrainingSession.objects.needing_attendance``."""
    return Count(
        "attendees",
        filter=Q(
            attendees__attendance=SessionAttendee.Attendance.PENDING,
            attendees__employee__is_active=True,
        ),
        distinct=True,
    )


def decorate_sessions(sessions, user, *, attendee=None):
    """Prepare sessions for ``_session_table.html``, applying the privacy rule.

    Sets ``show_needs_attendance`` (only for the owner, from
    ``pending_count``) and, when ``attendee`` is given, ``my_attendance`` and
    ``my_attendance_label`` for that one person's status (cleared unless the
    user may see it). Returns the sessions.
    """
    for session in sessions:
        session.show_needs_attendance = (
            getattr(session, "pending_count", 0) > 0
            and session.has_ended
            and not session.is_cancelled
            and visibility.can_see_needs_attendance(session, user)
        )
        value = getattr(session, "my_attendance", None)
        if attendee is None or not visibility.can_see_status(session, attendee, user):
            value = None
        session.my_attendance = value
        session.my_attendance_label = (
            SessionAttendee.Attendance(value).label if value else ""
        )
    return sessions
