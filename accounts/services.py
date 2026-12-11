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
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Profile

User = get_user_model()

TEMPORARY_PASSWORD_LENGTH = 14
# Letters and digits without look-alikes (0/O, 1/l/I), so the password can be
# read aloud or copied by hand without mistakes.
_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")


class InvalidResetToken(Exception):
    """The reset form's token is missing, wrong or already used."""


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
