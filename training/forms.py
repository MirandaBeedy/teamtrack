from django import forms
from django.utils import timezone

from accounts.scoping import visible_employees

from .models import Course


class CourseForm(forms.ModelForm):
    """A course's details. Model validation has the upload rules."""

    class Meta:
        model = Course
        fields = [
            "title",
            "description",
            "external_link",
            "material",
            "estimated_minutes",
        ]
        labels = {"estimated_minutes": "Estimated completion time (minutes)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.Textarea):
                widget.attrs.setdefault("class", "textarea w-full")
                widget.attrs.setdefault("rows", 5)
            elif name == "material":
                widget.attrs.setdefault("class", "file-input w-full")
            else:
                widget.attrs.setdefault("class", "input w-full")


class EmployeeChoices(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.get_full_name() or obj.username} ({obj.profile.employee_id})"


class AssignCourseForm(forms.Form):
    """Assign one course to several of the supervisor's active employees.

    The choices only offer the supervisor's own active employees, and the
    service checks eligibility again on the server.
    """

    course = forms.ModelChoiceField(
        queryset=Course.objects.all(),
        widget=forms.Select(attrs={"class": "select w-full"}),
    )
    employees = EmployeeChoices(
        queryset=None,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "checkbox checkbox-sm"}),
        error_messages={"required": "Choose at least one employee."},
    )
    due_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date", "class": "input w-full"}),
    )

    def __init__(self, *args, supervisor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employees"].queryset = (
            visible_employees(supervisor)
            .filter(is_active=True)
            .select_related("profile")
            .order_by("last_name", "first_name", "pk")
        )
        today = timezone.localdate()
        self.fields["due_date"].widget.attrs["min"] = today.isoformat()

    def clean_due_date(self):
        due_date = self.cleaned_data["due_date"]
        if due_date < timezone.localdate():
            raise forms.ValidationError("The due date can't be in the past.")
        return due_date


class CompleteAssignmentForm(forms.Form):
    note = forms.CharField(
        label="Completion note",
        required=False,
        max_length=4000,
        widget=forms.Textarea(attrs={"class": "textarea w-full", "rows": 3}),
        help_text="Optional. Once you submit, the completion can't be changed.",
    )
