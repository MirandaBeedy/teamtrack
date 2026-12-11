from django import forms
from django.utils import timezone

from accounts.scoping import visible_employees

from .models import Goal


class EmployeeChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.get_full_name() or obj.username} ({obj.profile.employee_id})"


class GoalForm(forms.ModelForm):
    """A new goal for one of the supervisor's active employees.

    The service checks the employee again on the server.
    """

    employee = EmployeeChoiceField(
        queryset=None, widget=forms.Select(attrs={"class": "select w-full"})
    )

    class Meta:
        model = Goal
        fields = [
            "employee",
            "title",
            "description",
            "success_criteria",
            "target_date",
        ]
        widgets = {
            "title": forms.TextInput(attrs={"class": "input w-full"}),
            "description": forms.Textarea(
                attrs={"class": "textarea w-full", "rows": 4}
            ),
            "success_criteria": forms.Textarea(
                attrs={"class": "textarea w-full", "rows": 3}
            ),
            "target_date": forms.DateInput(
                attrs={"type": "date", "class": "input w-full"}
            ),
        }

    def __init__(self, *args, supervisor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = (
            visible_employees(supervisor)
            .filter(is_active=True)
            .select_related("profile")
            .order_by("last_name", "first_name", "pk")
        )
        self.fields["target_date"].widget.attrs["min"] = (
            timezone.localdate().isoformat()
        )

    def clean_target_date(self):
        target_date = self.cleaned_data["target_date"]
        if target_date < timezone.localdate():
            raise forms.ValidationError("The target date can't be in the past.")
        return target_date


class GoalUpdateForm(forms.Form):
    """A progress update. The model requires a note, a percent, or both."""

    text = forms.CharField(
        label="Progress note",
        required=False,
        max_length=4000,
        widget=forms.Textarea(attrs={"class": "textarea w-full", "rows": 3}),
    )
    percent = forms.IntegerField(
        label="Percent complete",
        required=False,
        min_value=0,
        max_value=100,
        widget=forms.NumberInput(attrs={"class": "input w-32"}),
    )
