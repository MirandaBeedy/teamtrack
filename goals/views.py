from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import ListView

from accounts.mixins import (
    ProfileRequiredMixin,
    SupervisorRequiredMixin,
    require_supervisor,
)
from accounts.models import Profile
from accounts.scoping import visible_employees

from . import services
from .forms import GoalForm, GoalUpdateForm
from .models import Goal


def add_validation_errors(form, error):
    """Show a service's ValidationError on the form's matching fields."""
    for field, field_errors in error.message_dict.items():
        target = field if field in form.fields else None
        for message in field_errors:
            form.add_error(target, message)


class GoalMixin(ProfileRequiredMixin):
    """Looks up the goal in the user's scope: out of scope returns 404."""

    def get_goal(self):
        return get_object_or_404(
            Goal.objects.visible_to(self.request.user)
            .with_latest_percent()
            .select_related("employee", "created_by"),
            pk=self.kwargs["pk"],
        )


class GoalListView(ProfileRequiredMixin, ListView):
    """Goals in the user's scope, filtered by query parameters.

    ``status`` is active (default), overdue, completed, cancelled or all.
    ``employee`` narrows the list; an employee outside the user's scope
    simply matches nothing. Deactivated employees are included only with
    ``inactive=1``, so the default list (and the dashboard counts that will
    link here) shows the current team.
    """

    template_name = "goals/goal_list.html"
    context_object_name = "goals"
    paginate_by = 25

    STATUSES = {
        "active": "Active",
        "overdue": "Overdue",
        "completed": "Completed",
        "cancelled": "Cancelled",
        "all": "All",
    }

    def get_queryset(self):
        goals = (
            Goal.objects.visible_to(self.request.user)
            .with_latest_percent()
            .select_related("employee", "created_by")
        )
        params = self.request.GET
        status = params.get("status")
        self.status = status if status in self.STATUSES else "active"
        if self.status == "active":
            goals = goals.active()
        elif self.status == "overdue":
            goals = goals.overdue()
        elif self.status in ("completed", "cancelled"):
            goals = goals.filter(status=self.status).order_by("-closed_at", "-pk")
        self.include_inactive = params.get("inactive") == "1"
        if not self.include_inactive:
            goals = goals.filter(employee__is_active=True)
        self.employee_filter = None
        employee = params.get("employee", "")
        if employee.isdecimal():
            self.employee_filter = (
                visible_employees(self.request.user).filter(pk=employee).first()
            )
            goals = goals.filter(employee_id=employee)
        return goals

    def paginate_queryset(self, queryset, page_size):
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        query = self.request.GET.copy()
        query.pop("page", None)
        return super().get_context_data(
            status=self.status,
            status_options=self.STATUSES.items(),
            employee_filter=self.employee_filter,
            include_inactive=self.include_inactive,
            filter_query=query.urlencode(),
            can_manage=self.request.profile.role == Profile.Role.SUPERVISOR,
            **kwargs,
        )


class GoalCreateView(SupervisorRequiredMixin, View):
    """A supervisor sets a goal for one of their active employees."""

    template_name = "goals/goal_form.html"

    def get(self, request, *args, **kwargs):
        initial = {}
        employee = request.GET.get("employee", "")
        if employee.isdecimal():
            initial["employee"] = employee
        form = GoalForm(supervisor=request.user, initial=initial)
        return render(request, self.template_name, {"form": form})

    def post(self, request, *args, **kwargs):
        form = GoalForm(request.POST, supervisor=request.user)
        if form.is_valid():
            try:
                goal = services.create_goal(request.user, **form.cleaned_data)
            except ValidationError as error:
                add_validation_errors(form, error)
            else:
                messages.success(request, "Goal created. The employee can see it now.")
                return redirect("goals:detail", pk=goal.pk)
        return render(request, self.template_name, {"form": form})


class GoalDetailView(GoalMixin, View):
    def get(self, request, *args, **kwargs):
        goal = self.get_goal()
        return render(
            request,
            "goals/goal_detail.html",
            {
                "goal": goal,
                "updates": goal.updates.select_related("author"),
                "update_form": GoalUpdateForm(),
                "can_manage": request.profile.role == Profile.Role.SUPERVISOR,
            },
        )


class GoalUpdateCreateView(GoalMixin, View):
    """The employee or their current supervisor posts a progress update."""

    template_name = "goals/update_form.html"

    def get_active_goal(self):
        goal = self.get_goal()
        services.refuse_unless_active(goal)
        return goal

    def get(self, request, *args, **kwargs):
        goal = self.get_active_goal()
        return render(
            request, self.template_name, {"goal": goal, "form": GoalUpdateForm()}
        )

    def post(self, request, *args, **kwargs):
        goal = self.get_active_goal()
        form = GoalUpdateForm(request.POST)
        if form.is_valid():
            try:
                services.add_update(goal, request.user, **form.cleaned_data)
            except ValidationError as error:
                add_validation_errors(form, error)
            else:
                messages.success(request, "Progress update posted.")
                return redirect("goals:detail", pk=goal.pk)
        return render(request, self.template_name, {"goal": goal, "form": form})


class GoalStatusView(GoalMixin, View):
    """Base for the supervisor's status actions (POST only).

    Out of scope returns 404. The employee can see the goal but gets 403.
    """

    http_method_names = ["post"]
    success_message = ""

    def change_status(self, goal):
        raise NotImplementedError

    def post(self, request, *args, **kwargs):
        goal = self.get_goal()
        require_supervisor(request)
        self.change_status(goal)
        messages.success(request, self.success_message)
        return redirect("goals:detail", pk=goal.pk)


class GoalCompleteView(GoalStatusView):
    success_message = "Goal marked complete."

    def change_status(self, goal):
        services.complete_goal(goal, self.request.user)


class GoalCancelView(GoalStatusView):
    success_message = "Goal cancelled. It stays in the goal history."

    def change_status(self, goal):
        services.cancel_goal(goal, self.request.user)


class GoalReopenView(GoalStatusView):
    success_message = "Goal reopened."

    def change_status(self, goal):
        services.reopen_goal(goal, self.request.user)
