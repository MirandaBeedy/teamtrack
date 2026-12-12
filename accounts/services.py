"""Account services. Each runs full model validation before saving.

Temporary passwords exist in plain text only in memory: they are returned to
the view, which renders them once in its POST response. They are never stored
in the database (only the hash), the session, cookies, URLs, messages or logs.
"""

import secrets
import string

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Profile
from .scoping import visible_employees

User = get_user_model()

TEMPORARY_PASSWORD_LENGTH = 14
# Letters and digits without look-alikes (0/O, 1/l/I), so the password can be
# read aloud or copied by hand without mistakes.
_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")


class InvalidResetToken(Exception):
    """The reset form's token is missing, wrong or already used."""


class EmployeeAlreadyInactive(Exception):
    """The employee was already deactivated, so nothing was changed."""


def generate_temporary_password(user=None):
    """A random password from ``secrets`` that passes Django's validators.

    It always mixes lower case, upper case and digits. Candidates that fail
    AUTH_PASSWORD_VALIDATORS (for example, too similar to ``user``) are
    discarded and a new one is drawn.
    """
    while True:
        password = "".join(
            secrets.choice(_ALPHABET) for _ in range(TEMPORARY_PASSWORD_LENGTH)
        )
        if not (
            any(c.islower() for c in password)
            and any(c.isupper() for c in password)
            and any(c.isdigit() for c in password)
        ):
            continue
        try:
            validate_password(password, user)
        except ValidationError:
            continue
        return password


def onboard_employee(
    supervisor,
    *,
    username,
    first_name,
    last_name,
    email,
    employee_id,
    job_title,
    department="",
    hire_date=None,
):
    """Create an active employee on ``supervisor``'s team.

    Returns ``(user, temporary_password)``. The user and profile are saved
    together in one transaction: if anything fails, neither is kept. Raises
    ValidationError for invalid data.
    """
    user = User(
        username=username, first_name=first_name, last_name=last_name, email=email
    )
    password = generate_temporary_password(user)
    user.set_password(password)
    profile = Profile(
        user=user,
        role=Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        employee_id=employee_id,
        job_title=job_title,
        department=department,
        hire_date=hire_date,
        must_change_password=True,
    )
    # Validate both before writing anything. The user has no pk yet, so the
    # profile's link to it is checked again once it's saved.
    user.full_clean()
    profile.full_clean(exclude=["user"])
    with transaction.atomic():
        user.save()
        profile.user = user
        profile.full_clean()
        profile.save()
    return user, password


def end_user_sessions(user):
    """Delete every unexpired sign-in session belonging to ``user``.

    An approved Phase 8 security requirement, beyond the PRD's "login is
    refused": Django only blocks an inactive user's sessions, so without
    this they would work again after reactivation. Other users' sessions and
    anonymous sessions are kept. A session that can't be decoded reads as
    empty (Django's own decoding) and is kept. Nothing about the sessions is
    logged here. Returns how many were deleted.

    This reads the database session backend (the configured default) and
    decodes each unexpired session. That's fine at TeamTrack's scale; a much
    larger deployment would want a per-user index of sessions instead.
    """
    from django.contrib.auth import SESSION_KEY
    from django.contrib.sessions.models import Session

    user_id = user._meta.pk.value_to_string(user)
    keys = [
        session.session_key
        for session in Session.objects.filter(expire_date__gt=timezone.now())
        .only("session_key", "session_data")
        .iterator()
        if str(session.get_decoded().get(SESSION_KEY, "")) == user_id
    ]
    if not keys:
        return 0
    deleted, _ = Session.objects.filter(session_key__in=keys).delete()
    return deleted


def end_access(employee):
    """What deactivation does besides setting the account inactive.

    Ends the employee's sign-in sessions, then takes them off every future
    session (see ``remove_from_future_sessions``). Shared by the supervisor's
    deactivate action and admin. Runs in one transaction: if the session
    cleanup fails, the sign-in sessions are kept too.
    """
    with transaction.atomic():
        end_user_sessions(employee)
        remove_from_future_sessions(employee)


def remove_from_future_sessions(employee, *, supervisor=None):
    """Take ``employee`` off sessions that haven't started yet.

    Shared by deactivation and transfer. Only scheduled (non-cancelled)
    sessions whose start is strictly in the future are touched; with
    ``supervisor`` given, only that supervisor's sessions. Past and
    in-progress sessions keep the employee and their attendance, and
    cancelled sessions keep their history. A session left with no attendees
    is cancelled (status and ``cancelled_at``) and kept, never deleted.

    Runs in one transaction, so a failure changes nothing. Safe to repeat:
    a second call finds nothing left to change. Returns
    ``(sessions_left, sessions_cancelled)`` as counts.
    """
    from scheduling.models import SessionAttendee, TrainingSession

    with transaction.atomic():
        now = timezone.now()
        sessions = TrainingSession.objects.active().filter(
            start__gt=now, attendees__employee=employee
        )
        if supervisor is not None:
            sessions = sessions.filter(supervisor=supervisor)
        session_ids = list(sessions.values_list("pk", flat=True).distinct())
        if not session_ids:
            return 0, 0
        SessionAttendee.objects.filter(
            session__in=session_ids, employee=employee
        ).delete()
        emptied = TrainingSession.objects.filter(
            pk__in=session_ids, attendees__isnull=True
        )
        cancelled = 0
        for session in emptied:
            session.status = TrainingSession.Status.CANCELLED
            session.cancelled_at = now
            session.full_clean()
            session.save(update_fields=["status", "cancelled_at", "updated_at"])
            cancelled += 1
    return len(session_ids), cancelled


def deactivate_employee(employee, supervisor):
    """Deactivate one of ``supervisor``'s employees and clean up sessions.

    The account is set inactive, so Django's login backend refuses it, and
    its existing sign-in sessions are deleted, so reactivation never brings
    them back. The employee is taken off sessions that haven't started
    (see ``end_access``). Coaching,
    training, goals and session history are left as they are.

    The employee is re-read inside the transaction, so a transfer or a
    second deactivation since the page was shown is caught here: someone no
    longer on the team raises PermissionDenied, and an inactive employee
    raises EmployeeAlreadyInactive, both before anything changes. Only an
    administrator can reactivate.
    """
    profile = getattr(supervisor, "profile", None)
    if profile is None or profile.role != Profile.Role.SUPERVISOR:
        raise PermissionDenied("Only supervisors can deactivate employees.")
    with transaction.atomic():
        employee = visible_employees(supervisor).filter(pk=employee.pk).first()
        if employee is None:
            raise PermissionDenied("This employee isn't on your team.")
        if not employee.is_active:
            raise EmployeeAlreadyInactive
        employee.is_active = False
        employee.full_clean()
        employee.save(update_fields=["is_active"])
        end_access(employee)
    return employee


def reset_password(employee, token):
    """Give ``employee`` a new temporary password and return it.

    ``token`` comes from the reset form and is derived from the employee's
    current password hash, so it is single-use. It is re-read and checked
    inside the same transaction as the write: SQLite's IMMEDIATE mode takes
    the write lock at BEGIN, so two concurrent submissions of one token are
    serialized and the second sees the new hash and is refused.

    Changing the password ends the employee's existing sessions, because
    Django checks each session against the current password hash.
    """
    with transaction.atomic():
        employee = User.objects.select_related("profile").get(pk=employee.pk)
        if not token or not default_token_generator.check_token(employee, token):
            raise InvalidResetToken
        password = generate_temporary_password(employee)
        employee.set_password(password)
        employee.full_clean()
        employee.save(update_fields=["password"])
        profile = employee.profile
        profile.must_change_password = True
        profile.full_clean()
        profile.save(update_fields=["must_change_password"])
    return password
