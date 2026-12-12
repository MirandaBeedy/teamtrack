from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.cache import add_never_cache_headers
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import DetailView, FormView, ListView

from coaching.models import CoachingRecord
from goals.models import Goal
from scheduling.display import (
    attendance_of,
    decorate_sessions,
    pending_count,
    with_attendees,
)
from scheduling.models import SessionAttendee, TrainingSession
from training.models import TrainingAssignment

from . import services
from .forms import EmployeeCreateForm
from .mixins import ProfileRequiredMixin, SupervisorRequiredMixin, require_supervisor
from .models import Profile
from .scoping import visible_employees

EMPLOYEES_PER_PAGE = 25


class EmployeeListView(SupervisorRequiredMixin, ListView):
    """The supervisor's directory of their own current employees.

    Search, sort, filters and page all live in query parameters. Unknown
    values fall back to the defaults instead of raising errors.
    """

    template_name = "accounts/employee_list.html"
    context_object_name = "employees"
    paginate_by = EMPLOYEES_PER_PAGE

    SORTS = {
        "name": ("last_name", "first_name", "pk"),
        "-name": ("-last_name", "-first_name", "-pk"),
        "hire_date": (
            F("profile__hire_date").asc(nulls_last=True),
            "last_name",
            "first_name",
            "pk",
        ),
        "-hire_date": (
            F("profile__hire_date").desc(nulls_last=True),
            "last_name",
            "first_name",
            "pk",
        ),
    }
    SORT_LABELS = {
        "name": "Name (A–Z)",
        "-name": "Name (Z–A)",
        "hire_date": "Hire date (oldest first)",
        "-hire_date": "Hire date (newest first)",
    }
    STATUSES = {"active": "Active", "inactive": "Inactive", "all": "All"}

    def get_queryset(self):
        params = self.request.GET
        self.q = params.get("q", "").strip()
        self.sort = params.get("sort") if params.get("sort") in self.SORTS else "name"
        status = params.get("status")
        self.status = status if status in self.STATUSES else "active"
        self.department = params.get("department", "").strip()

        employees = visible_employees(self.request.user).select_related("profile")
        if self.status == "active":
            employees = employees.filter(is_active=True)
        elif self.status == "inactive":
            employees = employees.filter(is_active=False)
        if self.department:
            employees = employees.filter(profile__department=self.department)
        # Every word must match a name, employee ID or job title, so "Jordan
        # Ellis" and "support specialist" both work.
        for term in self.q.split():
            employees = employees.filter(
                Q(first_name__icontains=term)
                | Q(last_name__icontains=term)
                | Q(profile__employee_id__icontains=term)
                | Q(profile__job_title__icontains=term)
            )
        return employees.order_by(*self.SORTS[self.sort])

    def paginate_queryset(self, queryset, page_size):
        # get_page() turns a missing, non-numeric or out-of-range page into
        # the nearest valid page instead of a 404.
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        departments = (
            visible_employees(self.request.user)
            .exclude(profile__department="")
            .order_by("profile__department")
            .values_list("profile__department", flat=True)
            .distinct()
        )
        return super().get_context_data(
            q=self.q,
            sort=self.sort,
            status=self.status,
            department=self.department,
            departments=list(departments),
            sort_options=self.SORT_LABELS.items(),
            status_options=self.STATUSES.items(),
            **kwargs,
        )


class EmployeeDetailView(ProfileRequiredMixin, DetailView):
    """An employee's profile page with development-record tabs.

    Out-of-scope employees return 404. An employee sees their own page
    read-only, without any management actions.
    """

    template_name = "accounts/employee_detail.html"
    context_object_name = "employee"
    TABS = {
        "coaching": "Coaching",
        "training": "Training",
        "goals": "Goals",
        "sessions": "Sessions",
    }

    def get_queryset(self):
        return visible_employees(self.request.user).select_related(
            "profile", "profile__supervisor"
        )

    def get_context_data(self, **kwargs):
        tab = self.request.GET.get("tab")
        tab = tab if tab in self.TABS else "coaching"
        context = {}
        if tab == "coaching":
            # Same scoping as /coaching/, so employees never see drafts here.
            context["coaching_records"] = (
                CoachingRecord.objects.visible_to(self.request.user)
                .filter(employee=self.object)
                .select_related("employee", "author")
            )
        elif tab == "training":
            # Same scoping as /training/assignments/: open first by due date,
            # then completed, most recent first.
            context["training_assignments"] = (
                TrainingAssignment.objects.visible_to(self.request.user)
                .filter(employee=self.object)
                .select_related("employee", "course", "assigned_by")
                .order_by(F("completed_at").desc(nulls_first=True), "due_date", "pk")
            )
        elif tab == "goals":
            # Same scoping as /goals/: active first by target date, then
            # closed, most recent first.
            context["goals"] = (
                Goal.objects.visible_to(self.request.user)
                .filter(employee=self.object)
                .with_latest_percent()
                .select_related("employee", "created_by")
                .order_by(F("closed_at").desc(nulls_first=True), "target_date", "pk")
            )
        elif tab == "sessions":
            # Same scoping as /sessions/: the sessions this employee attends,
            # newest first, with only their own attendance status.
            sessions = (
                TrainingSession.objects.visible_to(self.request.user)
                # A subquery, not a join, so the attendee counts below still
                # count everyone on the session.
                .filter(
                    pk__in=SessionAttendee.objects.filter(employee=self.object).values(
                        "session"
                    )
                )
                .with_attendee_count()
                .annotate(my_attendance=attendance_of(self.object))
                .select_related("supervisor", "course")
                .order_by("-start", "-pk")
            )
            if self.request.profile.role == Profile.Role.SUPERVISOR:
                # Shown only on the supervisor's own sessions.
                sessions = sessions.annotate(pending_count=pending_count())
            sessions = with_attendees(sessions)
            context["sessions"] = decorate_sessions(
                list(sessions), self.request.user, attendee=self.object
            )
        return super().get_context_data(
            tab=tab,
            tabs=self.TABS.items(),
            can_manage=self.request.profile.role == Profile.Role.SUPERVISOR,
            **context,
            **kwargs,
        )


class PasswordChangeView(auth_views.PasswordChangeView):
    """Django's password change, which also clears the temporary-password flag.

    Django's view keeps the session valid (update_session_auth_hash).
    """

    success_url = reverse_lazy("dashboard:home")

    def form_valid(self, form):
        response = super().form_valid(form)
        profile = getattr(self.request.user, "profile", None)
        if profile is not None and profile.must_change_password:
            profile.must_change_password = False
            # A flag toggle with no business rules, so no full_clean() here:
            # it must not block a password change over unrelated profile data.
            profile.save(update_fields=["must_change_password"])
        messages.success(self.request, "Your password has been changed.")
        return response


def temporary_password_response(request, employee, password, *, created):
    """Show a temporary password once, in this response only, never cached."""
    response = render(
        request,
        "accounts/temporary_password.html",
        {"employee": employee, "temporary_password": password, "created": created},
    )
    add_never_cache_headers(response)
    return response


@method_decorator(never_cache, name="dispatch")
class EmployeeCreateView(SupervisorRequiredMixin, FormView):
    """Add an employee to the signed-in supervisor's team."""

    template_name = "accounts/employee_form.html"
    form_class = EmployeeCreateForm

    def form_valid(self, form):
        try:
            employee, password = services.onboard_employee(
                self.request.user, **form.cleaned_data
            )
        except ValidationError as error:
            for field, field_errors in error.message_dict.items():
                target = field if field in form.fields else None
                for message in field_errors:
                    form.add_error(target, message)
            return self.form_invalid(form)
        except IntegrityError:
            form.add_error(
                None,
                "That username or employee ID was just taken. Choose another.",
            )
            return self.form_invalid(form)
        return temporary_password_response(
            self.request, employee, password, created=True
        )


@method_decorator(never_cache, name="dispatch")
class ResetPasswordView(ProfileRequiredMixin, View):
    """Give one of the supervisor's employees a new temporary password.

    Out-of-scope employees return 404; employees (even for themselves) get 403.
    """

    def get_employee(self):
        employee = get_object_or_404(
            visible_employees(self.request.user), pk=self.kwargs["pk"]
        )
        require_supervisor(self.request)
        return employee

    def get(self, request, *args, **kwargs):
        employee = self.get_employee()
        return render(
            request,
            "accounts/reset_password.html",
            {
                "employee": employee,
                "token": default_token_generator.make_token(employee),
            },
        )

    def post(self, request, *args, **kwargs):
        employee = self.get_employee()
        try:
            password = services.reset_password(employee, request.POST.get("token"))
        except services.InvalidResetToken:
            messages.error(
                request,
                "That password reset was already used or is no longer valid, so "
                "nothing was changed. Start a new reset if one is still needed.",
            )
            return redirect("employees:detail", pk=employee.pk)
        return temporary_password_response(request, employee, password, created=False)


class DeactivateEmployeeView(ProfileRequiredMixin, View):
    """Deactivate one of the supervisor's employees, after confirmation.

    GET shows the confirmation page and changes nothing; only POST (with
    CSRF protection) deactivates. Out-of-scope employees return 404;
    employees (even for themselves) get 403. There is no reactivate action:
    only an administrator can reactivate, in Django admin.
    """

    def get_employee(self):
        employee = get_object_or_404(
            visible_employees(self.request.user), pk=self.kwargs["pk"]
        )
        require_supervisor(self.request)
        return employee

    def already_inactive(self, employee):
        messages.info(
            self.request,
            f"{employee.get_full_name() or employee.username} is already "
            "deactivated. Only an administrator can reactivate an account.",
        )
        return redirect("employees:detail", pk=employee.pk)

    def get(self, request, *args, **kwargs):
        employee = self.get_employee()
        if not employee.is_active:
            return self.already_inactive(employee)
        return render(
            request, "accounts/deactivate_employee.html", {"employee": employee}
        )

    def post(self, request, *args, **kwargs):
        employee = self.get_employee()
        try:
            services.deactivate_employee(employee, request.user)
        except services.EmployeeAlreadyInactive:
            return self.already_inactive(employee)
        messages.success(
            request,
            f"{employee.get_full_name() or employee.username} has been "
            "deactivated and can no longer sign in.",
        )
        return redirect("employees:detail", pk=employee.pk)


def csrf_failure(request, reason=""):
    """Friendly page for a refused CSRF check (settings.CSRF_FAILURE_VIEW).

    The request is still refused with 403: nothing about the check changes.
    The usual cause is a page rendered before a sign-in in another tab or
    window, which rotates the CSRF token. This page carries the current
    token, so its buttons work.
    """
    return render(
        request,
        "403_csrf.html",
        {"was_sign_out": request.path == reverse("accounts:logout")},
        status=403,
    )
