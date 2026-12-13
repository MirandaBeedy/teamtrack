from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from accounts.models import Profile
from accounts.scoping import visible_employees


class TrainingSessionQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Sessions ``user`` may reach.

        A supervisor reaches the sessions they own, plus (read-only) any
        session one of their current employees attends, so a transferred
        employee's history comes with them. An employee reaches only the
        sessions they attend.
        """
        profile = getattr(user, "profile", None)
        if profile is None:
            return self.none()
        attended = SessionAttendee.objects.filter(
            employee__in=visible_employees(user)
        ).values("session")
        if profile.role == Profile.Role.SUPERVISOR:
            return self.filter(models.Q(supervisor=user) | models.Q(pk__in=attended))
        return self.filter(pk__in=attended)

    def active(self):
        """Sessions that aren't cancelled."""
        return self.filter(status=TrainingSession.Status.SCHEDULED)

    def with_attendee_count(self):
        """Add ``attendee_count``, which decides individual or group."""
        return self.annotate(attendee_count=models.Count("attendees", distinct=True))

    def of_type(self, session_type):
        """``individual`` (one attendee) or ``group`` (more than one).

        Needs ``with_attendee_count()``. Anything else returns every session.
        """
        if session_type == "individual":
            return self.filter(attendee_count=1)
        if session_type == "group":
            return self.filter(attendee_count__gte=2)
        return self

    def ended(self):
        return self.filter(end__lte=timezone.now())

    def needing_attendance(self, user):
        """``user``'s own sessions that ended, aren't cancelled and still
        have an active attendee marked Pending.

        Deactivated attendees don't count: they're left off Needs Attention,
        though their attendance can still be recorded on the session page.
        Shared by the dashboard and the session list's needs_attendance filter.
        """
        pending = SessionAttendee.objects.filter(
            attendance=SessionAttendee.Attendance.PENDING, employee__is_active=True
        ).values("session")
        return self.filter(supervisor=user).active().ended().filter(pk__in=pending)

    def not_ended(self):
        return self.filter(end__gt=timezone.now())

    def overlapping(self, start, end):
        """Sessions that share any time with [start, end).

        Back-to-back sessions (one ends exactly when the other starts) don't
        overlap.
        """
        return self.filter(start__lt=end, end__gt=start)


class TrainingSession(models.Model):
    """An individual or group uptraining session a supervisor schedules.

    Never deleted: cancelling keeps it in history. Every write goes through
    ``scheduling.services``, which checks attendees and overlaps.
    """

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        CANCELLED = "cancelled", "Cancelled"

    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_sessions",
        limit_choices_to={"profile__role": Profile.Role.SUPERVISOR},
        editable=False,
    )
    title = models.CharField(max_length=200)
    start = models.DateTimeField()
    end = models.DateTimeField()
    location = models.CharField(
        "location or meeting link",
        max_length=255,
        help_text="A room, an address or an https:// meeting link.",
    )
    notes = models.TextField(blank=True)
    # Linking a course only describes the session's purpose. It never
    # completes a training assignment.
    course = models.ForeignKey(
        "training.Course",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sessions",
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.SCHEDULED
    )
    cancelled_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TrainingSessionQuerySet.as_manager()

    class Meta:
        ordering = ["start", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")),
                name="session_end_after_start",
                violation_error_message="The end time must be after the start time.",
            ),
            # A scheduled session has no cancel time; a cancelled one always does.
            models.CheckConstraint(
                condition=models.Q(status="scheduled", cancelled_at__isnull=True)
                | models.Q(status="cancelled", cancelled_at__isnull=False),
                name="session_cancelled_at_matches_status",
            ),
        ]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.start and self.end and self.end <= self.start:
            raise ValidationError({"end": "The end time must be after the start time."})

    @property
    def is_cancelled(self):
        return self.status == self.Status.CANCELLED

    @property
    def has_started(self):
        return timezone.now() >= self.start

    @property
    def has_ended(self):
        return timezone.now() >= self.end

    @property
    def is_group(self):
        """Group with more than one attendee, individual with one. Never stored."""
        count = getattr(self, "attendee_count", None)
        if count is None:
            count = self.attendees.count()
        return count > 1

    @property
    def type_label(self):
        return "Group" if self.is_group else "Individual"


class SessionAttendee(models.Model):
    """An employee on a session, with their attendance status."""

    class Attendance(models.TextChoices):
        PENDING = "pending", "Pending"
        ATTENDED = "attended", "Attended"
        ABSENT = "absent", "Absent"
        EXCUSED = "excused", "Excused"

    session = models.ForeignKey(
        TrainingSession, on_delete=models.CASCADE, related_name="attendees"
    )
    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="session_attendance",
        limit_choices_to={"profile__role": Profile.Role.EMPLOYEE},
    )
    attendance = models.CharField(
        max_length=10, choices=Attendance.choices, default=Attendance.PENDING
    )

    class Meta:
        ordering = ["employee__last_name", "employee__first_name", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "employee"],
                name="unique_session_attendee",
                violation_error_message="This employee is already on the session.",
            ),
        ]

    def __str__(self):
        return f"{self.employee} on session {self.session_id}"
