from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from accounts.models import Profile
from accounts.scoping import visible_employees


class CoachingRecordQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Records ``user`` may reach, through the shared employee scoping.

        A supervisor reaches every record of their current employees, drafts
        included. An employee reaches only their own shared records: drafts
        are excluded here, so no page, link or POST an employee can reach
        ever finds one (a direct link returns 404).
        """
        records = self.filter(employee__in=visible_employees(user))
        profile = getattr(user, "profile", None)
        if profile is None or profile.role != Profile.Role.SUPERVISOR:
            records = records.exclude(status=CoachingRecord.Status.DRAFT)
        return records

    def awaiting_acknowledgment(self):
        return self.filter(
            status=CoachingRecord.Status.SHARED, acknowledged_at__isnull=True
        )

    def follow_up_due(self):
        """Shared records whose follow-up is today or past and not completed."""
        return self.filter(
            status=CoachingRecord.Status.SHARED,
            follow_up_date__lte=timezone.localdate(),
            follow_up_completed_at__isnull=True,
        )


class CoachingRecord(models.Model):
    """A documented coaching conversation or piece of feedback.

    Lifecycle: draft -> shared -> acknowledged. Every state change goes
    through ``coaching.services``, which enforces the lock rules.
    """

    class RecordType(models.TextChoices):
        COACHING = "coaching", "Coaching"
        POSITIVE = "positive", "Positive Feedback"
        CORRECTIVE = "corrective", "Corrective Feedback"
        CHECK_IN = "check_in", "Check-in"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SHARED = "shared", "Shared"

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="coaching_records",
        limit_choices_to={"profile__role": Profile.Role.EMPLOYEE},
    )
    # Set once at creation. Edits and transfers never change it.
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authored_coaching_records",
        editable=False,
    )
    record_type = models.CharField("type", max_length=20, choices=RecordType.choices)
    conversation_date = models.DateField()
    notes = models.TextField("discussion notes")
    expectations = models.TextField("expectations or next steps", blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.DRAFT
    )
    acknowledged_at = models.DateTimeField(null=True, blank=True, editable=False)
    employee_comment = models.TextField(blank=True, editable=False)
    follow_up_completed_at = models.DateTimeField(null=True, blank=True, editable=False)
    follow_up_completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CoachingRecordQuerySet.as_manager()

    class Meta:
        ordering = ["-conversation_date", "-created_at", "-pk"]
        constraints = [
            # Only a shared record can be acknowledged.
            models.CheckConstraint(
                condition=models.Q(acknowledged_at__isnull=True)
                | models.Q(status="shared"),
                name="coaching_acknowledged_only_when_shared",
            ),
        ]

    def __str__(self):
        name = self.employee.get_full_name() or self.employee.username
        return f"{self.get_record_type_display()} for {name} ({self.conversation_date})"

    def clean(self):
        super().clean()
        if (
            self.follow_up_date
            and self.conversation_date
            and self.follow_up_date < self.conversation_date
        ):
            raise ValidationError(
                {
                    "follow_up_date": (
                        "The follow-up date can't be earlier than the "
                        "conversation date."
                    )
                }
            )

    @property
    def is_draft(self):
        return self.status == self.Status.DRAFT

    @property
    def is_acknowledged(self):
        return self.acknowledged_at is not None

    @property
    def awaits_acknowledgment(self):
        return self.status == self.Status.SHARED and not self.is_acknowledged

    @property
    def follow_up_due(self):
        """A follow-up date that is today or past and not yet completed."""
        return (
            self.follow_up_date is not None
            and self.follow_up_completed_at is None
            and self.follow_up_date <= timezone.localdate()
        )


class CoachingAddendum(models.Model):
    """A dated, attributed note added to a record. Never edited or deleted."""

    record = models.ForeignKey(
        CoachingRecord, on_delete=models.CASCADE, related_name="addenda"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    text = models.TextField()

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name_plural = "coaching addenda"

    def __str__(self):
        return f"Addendum to record {self.record_id} ({self.created_at:%Y-%m-%d})"
