"""Session services. Every session write goes through here.

Each service runs full model validation before saving. The conflict check
and the write share one transaction; with SQLite's IMMEDIATE mode that
transaction holds the write lock from its start, so two bookings made at the
same moment can't both pass the check. Views look the session up in the
user's scope first (404); the services then re-read it inside the
transaction and check the owner, its state and the current time again, so a
stale form can't get around them.
"""

from django.core.exceptions import NON_FIELD_ERRORS, PermissionDenied, ValidationError
from django.db import transaction
from django.utils import dateformat, timezone

from accounts.models import Profile
from accounts.scoping import visible_employees

from .models import SessionAttendee, TrainingSession


class SessionActionRefused(PermissionDenied):
    """The session's state doesn't allow this action (shown as a 403)."""


def _require_supervisor(user):
    profile = getattr(user, "profile", None)
    if profile is None or profile.role != Profile.Role.SUPERVISOR:
        raise PermissionDenied("Only supervisors can schedule sessions.")


def _clean_attendees(supervisor, attendees):
    """At least one attendee, no duplicates, all active members of the team."""
    ids = [employee.pk for employee in attendees]
    if not ids:
        raise ValidationError({"attendees": "Choose at least one attendee."})
    if len(set(ids)) != len(ids):
        raise ValidationError({"attendees": "Each employee can be added only once."})
    allowed = visible_employees(supervisor).filter(is_active=True, pk__in=ids)
    if allowed.count() != len(ids):
        raise ValidationError(
            {"attendees": "Choose only active members of your own team."}
        )


def describe_time(session):
    """'Mon, Dec 14, 9:00 AM – 10:00 AM' in Central time."""
    start = timezone.localtime(session.start)
    end = timezone.localtime(session.end)
    end_format = "g:i A" if start.date() == end.date() else "D, M j, g:i A"
    return (
        f"{dateformat.format(start, 'D, M j, g:i A')} – "
        f"{dateformat.format(end, end_format)}"
    )


def _describe_conflict(session, requester):
    """Name the session only when the requester may see it.

    Either way the message gives the title and time at most: never the
    location, notes or anyone else on the session.
    """
    when = describe_time(session)
    if TrainingSession.objects.visible_to(requester).filter(pk=session.pk).exists():
        return f"“{session.title}” ({when})"
    return f"another session ({when})"


def find_conflicts(supervisor, start, end, attendees, *, exclude=None):
    """Errors for anyone already booked into an active session at that time.

    A conflict is an active (non-cancelled) session that starts before
    ``end`` and ends after ``start``, so back-to-back sessions are fine.
    ``exclude`` is the session being edited. The supervisor running the
    session and every attendee are checked; each conflicting attendee gets
    their own message. Returns a dict for ValidationError, empty when there
    is no conflict. Call it inside the transaction that saves the session.
    """
    busy = TrainingSession.objects.active().overlapping(start, end)
    if exclude is not None:
        busy = busy.exclude(pk=exclude)
    errors = {}

    own = busy.filter(supervisor=supervisor).first()
    if own is not None:
        errors[NON_FIELD_ERRORS] = [
            f"You're already running {_describe_conflict(own, supervisor)} at "
            "that time."
        ]

    attendee_errors = []
    for employee in attendees:
        session = busy.filter(attendees__employee=employee).first()
        if session is not None:
            name = employee.get_full_name() or employee.username
            attendee_errors.append(
                f"{name} is already booked for "
                f"{_describe_conflict(session, supervisor)}."
            )
    if attendee_errors:
        errors["attendees"] = attendee_errors
    return errors


def _refuse_past_start(start):
    if start <= timezone.now():
        raise ValidationError({"start": "A session can't start in the past."})


def create_session(
    supervisor,
    *,
    title,
    start,
    end,
    location,
    attendees,
    notes="",
    course=None,
    allow_past=False,
):
    """Schedule a session for one or more of the supervisor's active employees.

    ``allow_past`` is for the ``seed`` command only, which needs past
    sessions to show attendance. No view passes it.
    """
    _require_supervisor(supervisor)
    attendees = list(attendees)
    with transaction.atomic():
        _clean_attendees(supervisor, attendees)
        session = TrainingSession(
            supervisor=supervisor,
            title=title.strip(),
            start=start,
            end=end,
            location=location.strip(),
            notes=notes.strip(),
            course=course,
        )
        session.full_clean()
        if not allow_past:
            _refuse_past_start(start)
        conflicts = find_conflicts(supervisor, start, end, attendees)
        if conflicts:
            raise ValidationError(conflicts)
        session.save()
        for employee in attendees:
            attendee = SessionAttendee(session=session, employee=employee)
            attendee.full_clean()
            attendee.save()
    return session


def _refuse_unless_owner(session, user, action):
    profile = getattr(user, "profile", None)
    if (
        profile is None
        or profile.role != Profile.Role.SUPERVISOR
        or session.supervisor_id != user.pk
    ):
        raise PermissionDenied(f"Only the supervisor who owns a session can {action}.")


def refuse_unless_editable(session, user):
    """Only the owner, only while scheduled and before the session starts.

    After the start, the supervisor records attendance instead. The edit and
    cancel views call this on GET and POST; the services call it again
    inside their transactions.
    """
    _refuse_unless_owner(session, user, "change it")
    if session.is_cancelled:
        raise SessionActionRefused("This session is cancelled, so it can't change.")
    if session.has_started:
        raise SessionActionRefused(
            "This session has already started, so it can't be changed or "
            "cancelled. Record attendance after it ends."
        )


def update_session(
    session,
    supervisor,
    *,
    title,
    start,
    end,
    location,
    attendees,
    notes="",
    course=None,
):
    """Change a scheduled session that hasn't started yet.

    Reschedules, edits the details and adds or removes attendees. At least
    one attendee must remain, and the overlap check runs again, ignoring
    this session's own current times.
    """
    attendees = list(attendees)
    with transaction.atomic():
        session = TrainingSession.objects.get(pk=session.pk)
        refuse_unless_editable(session, supervisor)
        _clean_attendees(supervisor, attendees)
        session.title = title.strip()
        session.start = start
        session.end = end
        session.location = location.strip()
        session.notes = notes.strip()
        session.course = course
        session.full_clean()
        _refuse_past_start(start)
        conflicts = find_conflicts(
            supervisor, start, end, attendees, exclude=session.pk
        )
        if conflicts:
            raise ValidationError(conflicts)
        session.save()
        keep = {employee.pk for employee in attendees}
        session.attendees.exclude(employee__in=keep).delete()
        existing = set(session.attendees.values_list("employee_id", flat=True))
        for employee in attendees:
            if employee.pk not in existing:
                attendee = SessionAttendee(session=session, employee=employee)
                attendee.full_clean()
                attendee.save()
    return session


def cancel_session(session, supervisor):
    """Cancel a scheduled session that hasn't started. It's never deleted.

    The attendees stay on it, so the history shows who it was planned for.
    """
    with transaction.atomic():
        session = TrainingSession.objects.get(pk=session.pk)
        refuse_unless_editable(session, supervisor)
        session.status = TrainingSession.Status.CANCELLED
        session.cancelled_at = timezone.now()
        session.full_clean()
        session.save(update_fields=["status", "cancelled_at", "updated_at"])
    return session


def refuse_unless_attendance_allowed(session, user):
    """Only the owning supervisor, only at or after the end, never cancelled.

    Raises PermissionDenied for anyone but the owner, and
    SessionActionRefused when the session's state or the time forbids it.
    The attendance view calls this on GET and POST; the service calls it
    again inside its transaction.
    """
    _refuse_unless_owner(session, user, "record attendance")
    if session.is_cancelled:
        raise SessionActionRefused(
            "This session is cancelled, so attendance can't be recorded."
        )
    if not session.has_ended:
        raise SessionActionRefused(
            "Attendance can be recorded only after the session has ended."
        )


def record_attendance(session, supervisor, statuses):
    """Record or correct attendance for a session's attendees.

    ``statuses`` maps attendee (SessionAttendee) pks to an attendance value.
    Every entry is validated before anything is saved, so an attendee from
    another session or an invalid value changes nothing.
    """
    with transaction.atomic():
        session = TrainingSession.objects.get(pk=session.pk)
        refuse_unless_attendance_allowed(session, supervisor)
        attendees = {
            attendee.pk: attendee
            for attendee in session.attendees.filter(pk__in=list(statuses))
        }
        if not statuses or len(attendees) != len(statuses):
            raise ValidationError(
                "Record attendance only for this session's attendees."
            )
        for pk, value in statuses.items():
            attendee = attendees[pk]
            attendee.attendance = value
            attendee.full_clean()
        for attendee in attendees.values():
            attendee.save(update_fields=["attendance"])
    return session
