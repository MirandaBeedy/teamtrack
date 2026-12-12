from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import ListView

from accounts.mixins import ProfileRequiredMixin, SupervisorRequiredMixin
from accounts.models import Profile
from accounts.scoping import visible_employees

from . import services, visibility
from .display import attendance_of, decorate_sessions, pending_count, with_attendees
from .forms import AttendanceForm, SessionForm
from .models import SessionAttendee, TrainingSession

SESSIONS_PER_PAGE = 25


def add_validation_errors(form, error):
    """Show a service's ValidationError on the form's matching fields."""
    for field, field_errors in error.message_dict.items():
        target = field if field in form.fields else None
        for message in field_errors:
            form.add_error(target, message)


class SessionMixin(ProfileRequiredMixin):
    """Looks up the session in the user's scope: out of scope returns 404."""

    def get_session(self):
        return get_object_or_404(
            TrainingSession.objects.visible_to(self.request.user)
            .with_attendee_count()
            .select_related("supervisor", "course"),
            pk=self.kwargs["pk"],
        )


class SessionListView(ProfileRequiredMixin, ListView):
    """Sessions in the user's scope, filtered by query parameters.

    ``show`` is upcoming (default), past, cancelled, needs_attendance or all.
    ``type`` is all, individual or group. ``employee`` narrows the list to
    one person; an employee outside the user's scope matches nothing.
    """

    template_name = "scheduling/session_list.html"
    context_object_name = "sessions"
    paginate_by = SESSIONS_PER_PAGE

    SHOW = {
        "upcoming": "Upcoming",
        "past": "Past",
        "cancelled": "Cancelled",
        "needs_attendance": "Needs attendance",
        "all": "All",
    }
    TYPES = {"all": "All types", "individual": "Individual", "group": "Group"}

    def show_options(self):
        """Employees don't get needs_attendance: it would reveal who else is
        still Pending. A crafted request for it falls back to upcoming."""
        if visibility.can_use_needs_attendance_filter(self.request.user):
            return self.SHOW
        return {k: v for k, v in self.SHOW.items() if k != "needs_attendance"}

    def get_queryset(self):
        user = self.request.user
        params = self.request.GET
        sessions = (
            TrainingSession.objects.visible_to(user)
            .with_attendee_count()
            .select_related("supervisor", "course")
        )
        if self.request.profile.role == Profile.Role.EMPLOYEE:
            sessions = sessions.annotate(my_attendance=attendance_of(user))
        else:
            # Shown only on the supervisor's own sessions (decorate_sessions).
            sessions = sessions.annotate(pending_count=pending_count())
        sessions = with_attendees(sessions)

        show = params.get("show")
        self.show = show if show in self.show_options() else "upcoming"
        if self.show == "upcoming":
            sessions = sessions.active().not_ended().order_by("start", "pk")
        elif self.show == "past":
            sessions = sessions.active().ended().order_by("-start", "-pk")
        elif self.show == "cancelled":
            sessions = sessions.filter(status=TrainingSession.Status.CANCELLED)
            sessions = sessions.order_by("-start", "-pk")
        elif self.show == "needs_attendance":
            sessions = self.needs_attendance(sessions).order_by("-start", "-pk")
        else:
            sessions = sessions.order_by("-start", "-pk")

        session_type = params.get("type")
        self.type = session_type if session_type in self.TYPES else "all"
        sessions = sessions.of_type(self.type)

        self.employee_filter = None
        employee = params.get("employee", "")
        if employee.isdecimal():
            self.employee_filter = visible_employees(user).filter(pk=employee).first()
            sessions = sessions.filter(
                pk__in=SessionAttendee.objects.filter(employee=employee).values(
                    "session"
                )
            )
        return sessions

    def needs_attendance(self, sessions):
        """The supervisor's own sessions that ended, aren't cancelled and
        still have at least one attendee marked Pending."""
        return (
            sessions.filter(supervisor=self.request.user)
            .active()
            .ended()
            .filter(pending_count__gt=0)
        )

    def paginate_queryset(self, queryset, page_size):
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        query = self.request.GET.copy()
        query.pop("page", None)
        context = super().get_context_data(
            show=self.show,
            show_options=self.show_options().items(),
            type=self.type,
            type_options=self.TYPES.items(),
            employee_filter=self.employee_filter,
            filter_query=query.urlencode(),
            can_schedule=self.request.profile.role == Profile.Role.SUPERVISOR,
            **kwargs,
        )
        own = self.request.user if self.request.profile.role == "employee" else None
        decorate_sessions(context["sessions"], self.request.user, attendee=own)
        return context


class SessionCreateView(SupervisorRequiredMixin, View):
    """A supervisor schedules a session for their own active employees.

    ``?date=YYYY-MM-DD`` fills in the date; the server still validates it on
    submit, and a past or unreadable date is simply left blank.
    """

    template_name = "scheduling/session_form.html"

    def get(self, request, *args, **kwargs):
        initial = {}
        try:
            day = date.fromisoformat(request.GET.get("date", ""))
        except ValueError:
            day = None
        if day is not None and day >= timezone.localdate():
            initial["date"] = day
        employee = request.GET.get("employee", "")
        if employee.isdecimal():
            initial["attendees"] = [employee]
        form = SessionForm(supervisor=request.user, initial=initial)
        return render(request, self.template_name, {"form": form})

    def post(self, request, *args, **kwargs):
        form = SessionForm(request.POST, supervisor=request.user)
        if form.is_valid():
            try:
                session = services.create_session(request.user, **form.service_kwargs())
            except ValidationError as error:
                add_validation_errors(form, error)
            else:
                messages.success(request, "Session scheduled.")
                return redirect("scheduling:detail", pk=session.pk)
        return render(request, self.template_name, {"form": form})


class SessionDetailView(SessionMixin, View):
    def get(self, request, *args, **kwargs):
        session = self.get_session()
        owner = visibility.is_owner(session, request.user)
        return render(
            request,
            "scheduling/session_detail.html",
            {
                "session": session,
                "attendee_rows": visibility.attendee_rows(session, request.user),
                "is_owner": owner,
                "can_edit": owner
                and not session.is_cancelled
                and not session.has_started,
                "can_record_attendance": owner
                and not session.is_cancelled
                and session.has_ended,
            },
        )


class SessionEditView(SessionMixin, View):
    """The owner reschedules or edits a session before it starts."""

    template_name = "scheduling/session_form.html"

    def get_editable_session(self):
        session = self.get_session()
        services.refuse_unless_editable(session, self.request.user)
        return session

    def get(self, request, *args, **kwargs):
        session = self.get_editable_session()
        form = SessionForm(
            supervisor=request.user, initial=SessionForm.initial_for(session)
        )
        return render(request, self.template_name, {"form": form, "session": session})

    def post(self, request, *args, **kwargs):
        session = self.get_editable_session()
        form = SessionForm(request.POST, supervisor=request.user)
        if form.is_valid():
            try:
                services.update_session(session, request.user, **form.service_kwargs())
            except ValidationError as error:
                add_validation_errors(form, error)
            else:
                messages.success(request, "Session updated.")
                return redirect("scheduling:detail", pk=session.pk)
        return render(request, self.template_name, {"form": form, "session": session})


class SessionCancelView(SessionMixin, View):
    """The owner cancels a session before it starts. It stays in history."""

    template_name = "scheduling/session_confirm_cancel.html"

    def get_cancellable_session(self):
        session = self.get_session()
        services.refuse_unless_editable(session, self.request.user)
        return session

    def get(self, request, *args, **kwargs):
        session = self.get_cancellable_session()
        return render(request, self.template_name, {"session": session})

    def post(self, request, *args, **kwargs):
        session = self.get_cancellable_session()
        services.cancel_session(session, request.user)
        messages.success(request, "Session cancelled. It stays in the history.")
        return redirect("scheduling:detail", pk=session.pk)


class SessionAttendanceView(SessionMixin, View):
    """The owning supervisor records or corrects attendance after the end."""

    template_name = "scheduling/attendance_form.html"

    def get_session(self):
        session = super().get_session()
        services.refuse_unless_attendance_allowed(session, self.request.user)
        return session

    def get(self, request, *args, **kwargs):
        session = self.get_session()
        form = AttendanceForm(session=session)
        return render(request, self.template_name, {"session": session, "form": form})

    def post(self, request, *args, **kwargs):
        session = self.get_session()
        form = AttendanceForm(request.POST, session=session)
        if form.is_valid():
            try:
                services.record_attendance(session, request.user, form.statuses())
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "Attendance saved.")
                return redirect("scheduling:detail", pk=session.pk)
        return render(request, self.template_name, {"session": session, "form": form})
