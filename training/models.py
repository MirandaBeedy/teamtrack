import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from accounts.models import Profile
from accounts.scoping import visible_employees

from .storage import protected_storage
from .validators import validate_material_extension, validate_material_size


def material_upload_to(instance, filename):
    """A unique folder per upload, keeping the original file name.

    Two uploads with the same name never collide or overwrite each other,
    and the download still uses the name the supervisor uploaded.
    """
    return f"course_materials/{uuid.uuid4().hex}/{filename}"


class Course(models.Model):
    """A course in the shared training catalog. Only its creator changes it."""

    title = models.CharField(max_length=200)
    description = models.TextField()
    external_link = models.URLField("external link", blank=True)
    material = models.FileField(
        upload_to=material_upload_to,
        storage=protected_storage,
        blank=True,
        max_length=255,
        validators=[validate_material_extension, validate_material_size],
        help_text="PDF, Word, PowerPoint, Excel, plain text, PNG or JPEG, up to 10 MB.",
    )
    estimated_minutes = models.PositiveIntegerField(
        "estimated completion time (minutes)",
        validators=[MinValueValidator(1)],
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_courses",
        editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title", "pk"]

    def __str__(self):
        return self.title

    @property
    def material_filename(self):
        """The stored file's name without its folder, used for downloads."""
        return self.material.name.rsplit("/", 1)[-1] if self.material else ""

    @property
    def estimated_time_display(self):
        hours, minutes = divmod(self.estimated_minutes or 0, 60)
        if hours and minutes:
            return f"{hours} h {minutes} min"
        if hours:
            return f"{hours} h"
        return f"{minutes} min"


# The validation error code of the duplicate-active-assignment rule, so
# services can tell that conflict apart from other validation errors.
DUPLICATE_ACTIVE_ASSIGNMENT = "duplicate_active_assignment"


class TrainingAssignmentQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Assignments ``user`` may reach, through the shared employee scoping.

        A supervisor reaches their current employees' assignments; an
        employee reaches only their own.
        """
        return self.filter(employee__in=visible_employees(user))

    def open(self):
        return self.filter(completed_at__isnull=True)

    def completed(self):
        return self.filter(completed_at__isnull=False)

    def overdue(self):
        """Open assignments whose due date is before today (Central time)."""
        return self.open().filter(due_date__lt=timezone.localdate())


class TrainingAssignment(models.Model):
    """A course assigned to an employee.

    At most one active (incomplete) assignment of a course per employee.
    Assign, complete and reopen go through ``training.services``. Overdue
    is calculated from the due date and completion, never stored.
    """

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="training_assignments",
        limit_choices_to={"profile__role": Profile.Role.EMPLOYEE},
    )
    course = models.ForeignKey(
        Course, on_delete=models.PROTECT, related_name="assignments"
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    due_date = models.DateField()
    completed_at = models.DateTimeField(null=True, blank=True)
    completion_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TrainingAssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["due_date", "pk"]
        constraints = [
            # At most one active (incomplete) assignment of a course per
            # employee. Completed assignments don't count, so a course can be
            # assigned again once the earlier assignment is complete.
            models.UniqueConstraint(
                fields=["employee", "course"],
                condition=models.Q(completed_at__isnull=True),
                name="unique_active_assignment",
                violation_error_code=DUPLICATE_ACTIVE_ASSIGNMENT,
                violation_error_message=(
                    "This employee already has an active assignment for this course."
                ),
            ),
        ]

    def __str__(self):
        return f"{self.course} for {self.employee}"

    @property
    def is_complete(self):
        return self.completed_at is not None

    @property
    def is_overdue(self):
        """Open with a due date before today (Central time). Never stored."""
        return self.completed_at is None and self.due_date < timezone.localdate()
