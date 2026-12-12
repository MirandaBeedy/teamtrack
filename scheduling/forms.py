from datetime import UTC, datetime

from django import forms
from django.utils import timezone

from accounts.scoping import visible_employees
from training.models import Course

from .models import SessionAttendee


def local_datetime(day, clock_time):
    """Combine a date and a time entered in Central time into an aware datetime.

    A time that doesn't exist (skipped when clocks spring forward) or happens
    twice (when clocks fall back) is refused instead of being guessed.
    """
    tz = timezone.get_current_timezone()
    value = datetime.combine(day, clock_time, tzinfo=tz)
    if value.utcoffset() == value.replace(fold=1).utcoffset():
        return value
    round_trip = value.astimezone(UTC).astimezone(tz)
    if round_trip.replace(tzinfo=None) != value.replace(tzinfo=None):
        message = (
            f"{clock_time:%H:%M} doesn't exist on {day:%b %d, %Y} because the "
            "clocks spring forward. Choose another time."
        )
    else:
        message = (
            f"{clock_time:%H:%M} happens twice on {day:%b %d, %Y} because the "
            "clocks fall back. Choose another time."
        )
    raise forms.ValidationError(message)


class EmployeeMultipleChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.get_full_name() or obj.username} ({obj.profile.employee_id})"


class SessionForm(forms.Form):
    """A session on one day, entered in Central time.

    The service checks attendees, the start time and overlaps again on the
    server.
    """

    title = forms.CharField(
        max_length=200, widget=forms.TextInput(attrs={"class": "input w-full"})
    )
    date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date", "class": "input w-full"})
    )
    start_time = forms.TimeField(
        label="Start time (Central)",
        widget=forms.TimeInput(attrs={"type": "time", "class": "input w-full"}),
    )
    end_time = forms.TimeField(
        label="End time (Central)",
        widget=forms.TimeInput(attrs={"type": "time", "class": "input w-full"}),
    )
    location = forms.CharField(
        label="Location or meeting link",
        max_length=255,
        help_text="A room, an address or an https:// meeting link.",
        widget=forms.TextInput(attrs={"class": "input w-full"}),
    )
    attendees = EmployeeMultipleChoiceField(
        queryset=None,
        help_text="One attendee makes an individual session; more make a group.",
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Choose at least one attendee."},
    )
    course = forms.ModelChoiceField(
        label="Linked course",
        queryset=Course.objects.all(),
        required=False,
        help_text="Describes the session only. It never completes an assignment.",
        widget=forms.Select(attrs={"class": "select w-full"}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "textarea w-full", "rows": 3}),
    )

    def __init__(self, *args, supervisor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["attendees"].queryset = (
            visible_employees(supervisor)
            .filter(is_active=True)
            .select_related("profile")
            .order_by("last_name", "first_name", "pk")
        )
        self.fields["date"].widget.attrs["min"] = timezone.localdate().isoformat()

    @classmethod
    def initial_for(cls, session):
        start = timezone.localtime(session.start)
        end = timezone.localtime(session.end)
        return {
            "title": session.title,
            "date": start.date(),
            "start_time": start.time(),
            "end_time": end.time(),
            "location": session.location,
            "attendees": list(session.attendees.values_list("employee", flat=True)),
            "course": session.course_id,
            "notes": session.notes,
        }

    def clean_date(self):
        day = self.cleaned_data["date"]
        if day < timezone.localdate():
            raise forms.ValidationError("Sessions can't be scheduled in the past.")
        return day

    def clean(self):
        cleaned = super().clean()
        day = cleaned.get("date")
        start_time = cleaned.get("start_time")
        end_time = cleaned.get("end_time")
        if day is None or start_time is None or end_time is None:
            return cleaned
        try:
            cleaned["start"] = local_datetime(day, start_time)
        except forms.ValidationError as error:
            self.add_error("start_time", error)
        try:
            cleaned["end"] = local_datetime(day, end_time)
        except forms.ValidationError as error:
            self.add_error("end_time", error)
        if "start" in cleaned and "end" in cleaned:
            if cleaned["end"] <= cleaned["start"]:
                self.add_error("end_time", "The end time must be after the start time.")
            elif cleaned["start"] <= timezone.now():
                self.add_error("start_time", "A session can't start in the past.")
        return cleaned

    def service_kwargs(self):
        data = self.cleaned_data
        return {
            "title": data["title"],
            "start": data["start"],
            "end": data["end"],
            "location": data["location"],
            "attendees": list(data["attendees"]),
            "course": data["course"],
            "notes": data["notes"],
        }


class AttendanceForm(forms.Form):
    """One attendance choice per attendee on the session.

    Fields exist only for this session's attendees, so anything else in a
    crafted POST is ignored.
    """

    def __init__(self, *args, session, **kwargs):
        super().__init__(*args, **kwargs)
        self.attendees = list(session.attendees.select_related("employee"))
        for attendee in self.attendees:
            self.fields[self.field_name(attendee)] = forms.ChoiceField(
                label=attendee.employee.get_full_name() or attendee.employee.username,
                choices=SessionAttendee.Attendance.choices,
                initial=attendee.attendance,
                widget=forms.Select(attrs={"class": "select select-sm"}),
            )

    @staticmethod
    def field_name(attendee):
        return f"attendee_{attendee.pk}"

    def rows(self):
        """(attendee, bound field) pairs for the template."""
        return [(a, self[self.field_name(a)]) for a in self.attendees]

    def statuses(self):
        """Attendee pk -> chosen attendance, for the service."""
        return {a.pk: self.cleaned_data[self.field_name(a)] for a in self.attendees}
