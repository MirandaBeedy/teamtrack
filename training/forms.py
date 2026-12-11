from django import forms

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
