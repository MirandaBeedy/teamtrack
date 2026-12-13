"""Dashboard queries.

Each count reuses the scoping and the queryset rule of the list it links to,
and leaves out deactivated employees as those lists do by default, so a
count always matches what its link shows.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone

from accounts.scoping import visible_employees
from coaching.models import CoachingRecord
from goals.models import Goal
from scheduling.calendar import day_start
from scheduling.models import TrainingSession
from training.models import TrainingAssignment


@dataclass
class Attention:
    """One Needs Attention category: a count linking to its filtered list."""

    key: str
    label: str
    count: int
    url: str


def assignments(user):
    return TrainingAssignment.objects.visible_to(user).filter(employee__is_active=True)


def goals(user):
    return Goal.objects.visible_to(user).filter(employee__is_active=True)


def coaching(user):
    return CoachingRecord.objects.visible_to(user).filter(employee__is_active=True)


def sessions_needing_attendance(user):
    """Needs Attention: links to ``/sessions/?show=needs_attendance``."""
    return TrainingSession.objects.needing_attendance(user)


def needs_attention(user):
    """The supervisor's Needs Attention categories, in display order."""

    def link(name, query):
        return f"{reverse(name)}?{query}"

    return [
        Attention(
            "overdue_training",
            "Overdue training",
            assignments(user).overdue().count(),
            link("training:assignment_list", "status=overdue"),
        ),
        Attention(
            "overdue_goals",
            "Overdue goals",
            goals(user).overdue().count(),
            link("goals:list", "status=overdue"),
        ),
        Attention(
            "awaiting_acknowledgment",
            "Coaching awaiting acknowledgment",
            coaching(user).awaiting_acknowledgment().count(),
            link("coaching:list", "status=awaiting"),
        ),
        Attention(
            "follow_ups_due",
            "Coaching follow-ups due",
            coaching(user).follow_up_due().count(),
            link("coaching:list", "status=follow_up_due"),
        ),
        Attention(
            "sessions_need_attendance",
            "Sessions needing attendance",
            sessions_needing_attendance(user).count(),
            link("scheduling:list", "show=needs_attendance"),
        ),
    ]


@dataclass
class WeekAhead:
    """This Week: sessions, training due and goal targets."""

    sessions: list
    training: list
    goals: list
    last: date


def this_week(user):
    """Today through today + ``DUE_SOON_DAYS`` - 1 (Central days).

    Overdue items belong to Needs Attention, so nothing before today shows.
    Sessions that already ended or were cancelled are left out.
    """
    today = timezone.localdate()
    last = today + timedelta(days=settings.DUE_SOON_DAYS - 1)
    sessions = (
        TrainingSession.objects.visible_to(user)
        .active()
        .not_ended()
        .filter(start__lt=day_start(last + timedelta(days=1)))
        .order_by("start")
    )
    training = (
        assignments(user)
        .open()
        .filter(due_date__range=(today, last))
        .select_related("employee", "course")
        .order_by("due_date", "employee__last_name", "pk")
    )
    upcoming_goals = (
        goals(user)
        .active()
        .filter(target_date__range=(today, last))
        .select_related("employee")
        .order_by("target_date", "employee__last_name", "pk")
    )
    return WeekAhead(
        sessions=list(sessions),
        training=list(training),
        goals=list(upcoming_goals),
        last=last,
    )


def _count_per_employee(records):
    """Subquery: how many of ``records`` belong to the outer employee."""
    counted = (
        records.filter(employee=OuterRef("pk"))
        .order_by()
        .values("employee")
        .annotate(n=Count("pk"))
        .values("n")
    )
    return Coalesce(Subquery(counted, output_field=IntegerField()), 0)


def roster(user):
    """The supervisor's active employees with the counts the roster links to.

    Each count uses the rule of its linked list: open training
    (``/training/assignments/?employee=``), active goals
    (``/goals/?employee=``) and coaching awaiting acknowledgment
    (``/coaching/?status=awaiting&employee=``).
    """
    return (
        visible_employees(user)
        .filter(is_active=True)
        .select_related("profile")
        .annotate(
            open_training=_count_per_employee(assignments(user).open()),
            active_goals=_count_per_employee(goals(user).active()),
            unacknowledged=_count_per_employee(
                coaching(user).awaiting_acknowledgment()
            ),
        )
        .order_by("last_name", "first_name", "username")
    )


def my_drafts(user):
    """The supervisor's own unshared coaching records, newest first."""
    return (
        coaching(user)
        .filter(author=user, status=CoachingRecord.Status.DRAFT)
        .select_related("employee")
        .order_by("-updated_at", "-pk")
    )


@dataclass
class EmployeeHome:
    """The employee dashboard: Action Needed, upcoming sessions, goals."""

    to_acknowledge: list
    open_training: list
    upcoming_sessions: list
    active_goals: list


def employee_home(user):
    """The employee's own items. Each section matches the list it links to:
    ``/coaching/?status=awaiting``, ``/training/assignments/`` (open),
    ``/sessions/`` (upcoming) and ``/goals/`` (active).

    Upcoming sessions show no attendance at all, so nobody else's status
    can leak.
    """
    return EmployeeHome(
        to_acknowledge=list(
            CoachingRecord.objects.visible_to(user)
            .awaiting_acknowledgment()
            .select_related("author")
            .order_by("conversation_date", "pk")
        ),
        open_training=list(
            TrainingAssignment.objects.visible_to(user)
            .open()
            .select_related("course")
            .order_by("due_date", "pk")
        ),
        upcoming_sessions=list(
            TrainingSession.objects.visible_to(user)
            .active()
            .not_ended()
            .select_related("supervisor", "course")
            .order_by("start", "pk")
        ),
        active_goals=list(
            Goal.objects.visible_to(user)
            .active()
            .with_latest_percent()
            .order_by("target_date", "pk")
        ),
    )
