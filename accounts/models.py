from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Profile(models.Model):
    """TeamTrack data for a built-in User. Never created automatically."""

    class Role(models.TextChoices):
        SUPERVISOR = "supervisor", "Supervisor"
        EMPLOYEE = "employee", "Employee"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="direct_reports",
        # Field validation enforces this filter, so this message is the one
        # shown when the chosen user isn't a supervisor account.
        limit_choices_to={"profile__role": Role.SUPERVISOR},
        error_messages={"invalid": "The supervisor must be a supervisor account."},
    )
    employee_id = models.CharField("employee ID", max_length=20, unique=True)
    job_title = models.CharField(max_length=100)
    department = models.CharField(max_length=100, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    must_change_password = models.BooleanField(default=False)

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self):
        name = self.user.get_full_name() or self.user.username
        return f"{name} ({self.employee_id})"

    def _role_rule_errors(self):
        """Role rules that field validation can't express (shared by clean())."""
        if self.role == self.Role.EMPLOYEE and self.supervisor_id is None:
            return ["An employee must have a supervisor."]
        if self.role == self.Role.SUPERVISOR and self.supervisor_id is not None:
            return ["A supervisor can't have a supervisor."]
        return []

    def clean(self):
        super().clean()
        # "The supervisor must be a supervisor account" is enforced by the
        # supervisor field's limit_choices_to, so it isn't repeated here.
        errors = self._role_rule_errors()
        if errors:
            raise ValidationError({"supervisor": errors})

    def has_valid_role(self):
        """Whether this stored profile still satisfies every role rule.

        Used on each app request, so it checks only the role rules (the same
        ones full_clean() applies) and skips full_clean()'s uniqueness queries.
        A profile can become invalid after saving, for example when its
        supervisor is demoted by an update that skips validation.
        """
        if self.role not in self.Role.values or self._role_rule_errors():
            return False
        if self.supervisor_id is None:
            return True
        supervisor_profile = getattr(self.supervisor, "profile", None)
        return (
            supervisor_profile is not None
            and supervisor_profile.role == self.Role.SUPERVISOR
        )
