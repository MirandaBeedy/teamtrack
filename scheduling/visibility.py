"""Who sees attendance statuses and session controls. One place for the rule.

Every page that shows a session (details, lists, the profile tab, and later
the calendar and dashboards) asks these helpers instead of deciding in a
template. They decide display only; the services enforce every action on
the server whatever is shown.

The rule:

- The supervisor who owns a session sees every attendee's status, gets the
  session's controls and sees whether attendance is still Pending.
- An employee sees their own status only. They see who else attends, never
  how anyone else's attendance was recorded.
- A supervisor who sees a session only because one of their current
  employees attends it (for example after a transfer) sees those employees'
  statuses only, and gets no controls.
"""

from collections import namedtuple

from accounts.models import Profile

AttendeeRow = namedtuple("AttendeeRow", ["attendee", "show_status"])


def _role(user):
    return getattr(getattr(user, "profile", None), "role", None)


def is_owner(session, user):
    """Whether ``user`` is the supervisor who owns ``session``."""
    return _role(user) == Profile.Role.SUPERVISOR and session.supervisor_id == user.pk


def can_see_status(session, employee, user):
    """Whether ``user`` may see ``employee``'s attendance on ``session``.

    Reads ``employee.profile.supervisor_id`` for the current-supervisor case,
    so callers should load the profile with the employee.
    """
    if is_owner(session, user) or employee.pk == user.pk:
        return True
    if _role(user) != Profile.Role.SUPERVISOR:
        return False
    profile = getattr(employee, "profile", None)
    return profile is not None and profile.supervisor_id == user.pk


def attendee_rows(session, user):
    """The session's attendees, each with whether ``user`` sees the status.

    Names are always included: anyone who can see the session sees who
    attends it.
    """
    attendees = session.attendees.select_related("employee", "employee__profile")
    return [
        AttendeeRow(attendee, can_see_status(session, attendee.employee, user))
        for attendee in attendees
    ]


def can_see_needs_attendance(session, user):
    """Whether ``user`` may see that the session still has Pending attendees.

    That signal summarizes everyone's attendance, so only the owner gets it.
    """
    return is_owner(session, user)


def can_use_needs_attendance_filter(user):
    """Only supervisors get the needs-attendance filter (for their own sessions)."""
    return _role(user) == Profile.Role.SUPERVISOR
