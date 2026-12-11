"""Goal services. Every goal write goes through here.

Each service runs full model validation before saving. Views look the goal up
in the user's scope first (404). The services then check the acting user and
the goal's state again inside the transaction, using what's in the database
at that moment, so a transfer or status change that lands first is seen.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import Profile
from accounts.scoping import visible_employees

from .models import Goal, GoalUpdate


class GoalActionRefused(PermissionDenied):
    """The goal's state doesn't allow this action (shown as a 403)."""


def refuse_unless_active(goal):
    """Completed and cancelled goals are read-only until reopened."""
    if not goal.is_active:
        raise GoalActionRefused(
            f"This goal is {goal.get_status_display().lower()}, so it's "
            "read-only until a supervisor reopens it."
        )


def _is_current_supervisor(goal, user):
    """True when ``user`` supervises the goal's employee right now."""
    return Profile.objects.filter(
        user=goal.employee_id,
        supervisor=user,
        supervisor__profile__role=Profile.Role.SUPERVISOR,
    ).exists()


def _refuse_unless_current_supervisor(goal, user):
    if not _is_current_supervisor(goal, user):
        raise PermissionDenied(
            "Only the employee's current supervisor can change a goal's status."
        )


def create_goal(
    supervisor, employee, *, title, description, target_date, success_criteria=""
):
    """Create an active goal for one of the supervisor's active employees.

    The employee sees it right away: goals have no drafts.
    """
    profile = getattr(supervisor, "profile", None)
    if profile is None or profile.role != Profile.Role.SUPERVISOR:
        raise PermissionDenied("Only supervisors can create goals.")
    with transaction.atomic():
        if (
            not visible_employees(supervisor)
            .filter(is_active=True, pk=employee.pk)
            .exists()
        ):
            raise ValidationError(
                {"employee": "Choose an active member of your own team."}
            )
        goal = Goal(
            employee=employee,
            created_by=supervisor,
            title=title.strip(),
            description=description.strip(),
            success_criteria=success_criteria.strip(),
            target_date=target_date,
        )
        goal.full_clean()
        goal.save()
    return goal


def add_update(goal, author, *, text="", percent=None):
    """Add a dated, attributed progress update to an active goal.

    The employee and their current supervisor both post updates. Updates
    are never edited or deleted. The goal is re-read inside the transaction,
    so a form opened before the goal was closed is refused.
    """
    with transaction.atomic():
        goal = Goal.objects.get(pk=goal.pk)
        if author.pk != goal.employee_id and not _is_current_supervisor(goal, author):
            raise PermissionDenied(
                "Only the employee and their current supervisor can post progress."
            )
        refuse_unless_active(goal)
        update = GoalUpdate(
            goal=goal, author=author, text=text.strip(), percent=percent
        )
        update.full_clean()
        update.save()
    return update


def _close(goal, user, status):
    with transaction.atomic():
        goal = Goal.objects.get(pk=goal.pk)
        _refuse_unless_current_supervisor(goal, user)
        refuse_unless_active(goal)
        goal.status = status
        goal.closed_at = timezone.now()
        goal.full_clean()
        goal.save(update_fields=["status", "closed_at", "updated_at"])
    return goal


def complete_goal(goal, user):
    """Mark an active goal completed. It becomes read-only."""
    return _close(goal, user, Goal.Status.COMPLETED)


def cancel_goal(goal, user):
    """Cancel an active goal. It stays in history and becomes read-only."""
    return _close(goal, user, Goal.Status.CANCELLED)


def reopen_goal(goal, user):
    """Make a completed or cancelled goal active again.

    Clears the closing time. Everything else, including the target date, the
    original creator and the progress history, is kept.
    """
    with transaction.atomic():
        goal = Goal.objects.get(pk=goal.pk)
        _refuse_unless_current_supervisor(goal, user)
        if goal.is_active:
            raise GoalActionRefused("This goal is already active.")
        goal.status = Goal.Status.ACTIVE
        goal.closed_at = None
        goal.full_clean()
        goal.save(update_fields=["status", "closed_at", "updated_at"])
    return goal
