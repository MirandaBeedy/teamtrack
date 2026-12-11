from django import forms
from django.utils import timezone

from accounts.scoping import visible_employees

from .models import CoachingRecord


def _style(form):
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, forms.Select):
            widget.attrs.setdefault("class", "select w-full")
        elif isinstance(widget, forms.Textarea):
            widget.attrs.setdefault("class", "textarea w-full")
            widget.attrs.setdefault("rows", 4)
        else:
            widget.attrs.setdefault("class", "input w-full")


class EmployeeChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.get_full_name() or obj.username} ({obj.profile.employee_id})"


class CoachingRecordForm(forms.ModelForm):
    """Content of a record. Model validation (via the service) has the rules."""

    class Meta:
        model = CoachingRecord
        fields = [
            "record_type",
            "conversation_date",
            "notes",
            "expectations",
            "follow_up_date",
        ]
        widgets = {
            "conversation_date": forms.DateInput(attrs={"type": "date"}),
            "follow_up_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)


class CoachingRecordCreateForm(CoachingRecordForm):
    """A new record: also chooses one of the supervisor's active employees."""

    employee = EmployeeChoiceField(queryset=None)

    class Meta(CoachingRecordForm.Meta):
        fields = ["employee", *CoachingRecordForm.Meta.fields]

    def __init__(self, *args, supervisor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = (
            visible_employees(supervisor)
            .filter(is_active=True)
            .select_related("profile")
            .order_by("last_name", "first_name", "pk")
        )
        self.fields["employee"].widget.attrs.setdefault("class", "select w-full")
        self.fields["conversation_date"].initial = timezone.localdate()


class AcknowledgeForm(forms.Form):
    comment = forms.CharField(
        label="Your comment",
        required=False,
        max_length=4000,
        widget=forms.Textarea(attrs={"class": "textarea w-full", "rows": 4}),
        help_text="Optional. Once you submit, your comment can't be changed.",
    )


class AddendumForm(forms.Form):
    text = forms.CharField(
        label="Addendum",
        max_length=4000,
        widget=forms.Textarea(attrs={"class": "textarea w-full", "rows": 3}),
        help_text="Dated and attributed to you. It can't be edited or deleted later.",
    )
