from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from accounts.models import Profile
from accounts.scoping import visible_employees


class GoalQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Goals ``user`` may reach, through the shared employee scoping.

        A supervisor reaches their current employees' goals; an employee
        reaches only their own.
        """
        return self.filter(employee__in=visible_employees(user))

    def active(self):
        return self.filter(status=Goal.Status.ACTIVE)

    def overdue(self):
        """Active goals whose target date is before today (Central time)."""
        return self.active().filter(target_date__lt=timezone.localdate())

    def with_latest_percent(self):
        """Add ``latest_percent``: the percent of the newest update that has one.

        Text-only updates are ignored, so they never hide a reported percent.
        None means no percent was reported. Two updates with the same
        timestamp are ordered by pk. Calculated in the goal query itself, so
        a list needs no query per goal, and never stored.
        """
        reported = GoalUpdate.objects.filter(
            goal=models.OuterRef("pk"), percent__isnull=False
        ).order_by("-created_at", "-pk")
        return self.annotate(
            latest_percent=models.Subquery(reported.values("percent")[:1])
        )


class Goal(models.Model):
    """A development goal a supervisor sets for an employee.

    There are no drafts: the employee sees a goal as soon as it's created.
    Status changes and progress updates go through ``goals.services``.
    """

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="goals",
        limit_choices_to={"profile__role": Profile.Role.EMPLOYEE},
    )
    # Set once at creation. Status changes and transfers never change it.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        editable=False,
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    success_criteria = models.TextField(blank=True)
    target_date = models.DateField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    # When the goal was completed or cancelled. Cleared when it's reopened.
    closed_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = GoalQuerySet.as_manager()

    class Meta:
        ordering = ["target_date", "pk"]
        constraints = [
            # An active goal has no closing time; a closed goal always has one.
            models.CheckConstraint(
                condition=models.Q(status="active", closed_at__isnull=True)
                | models.Q(
                    status__in=["completed", "cancelled"], closed_at__isnull=False
                ),
                name="goal_closed_at_matches_status",
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE

    @property
    def is_overdue(self):
        """Active with a target date before today (Central time). Never stored."""
        return self.is_active and self.target_date < timezone.localdate()


class GoalUpdate(models.Model):
    """A dated, attributed progress update. Never edited or deleted.

    Holds a percent, a note, or both. Zero is a valid percent.
    """

    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="updates")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    text = models.TextField("progress note", blank=True)
    percent = models.SmallIntegerField(
        "percent complete",
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(percent__isnull=True)
                | models.Q(percent__gte=0, percent__lte=100),
                name="goal_update_percent_0_to_100",
                violation_error_message="Percent must be between 0 and 100.",
            ),
        ]

    def __str__(self):
        return f"Update to goal {self.goal_id} ({self.created_at:%Y-%m-%d})"

    def clean(self):
        super().clean()
        if self.percent is None and not (self.text or "").strip():
            raise ValidationError("Enter a progress note, a percent complete, or both.")
