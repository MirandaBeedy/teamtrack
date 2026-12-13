from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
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
from .forms import (
    AcknowledgeForm,
    AddendumForm,
    CoachingRecordCreateForm,
    CoachingRecordForm,
)
from .models import CoachingRecord


def add_validation_errors(form, error):
    """Show a service's ValidationError on the form's matching fields."""
    for field, field_errors in error.message_dict.items():
        target = field if field in form.fields else None
        for message in field_errors:
            form.add_error(target, message)


class CoachingRecordMixin(ProfileRequiredMixin):
    """Looks up the record in the user's scope: out of scope returns 404."""

    def get_record(self):
        return get_object_or_404(
            CoachingRecord.objects.visible_to(self.request.user).select_related(
                "employee", "employee__profile", "author"
            ),
            pk=self.kwargs["pk"],
        )


class CoachingListView(ProfileRequiredMixin, ListView):
    """Coaching records in the user's scope, filterable by query parameters.

    ``status`` is all (default), draft, awaiting, acknowledged or
    follow_up_due. ``employee`` narrows the list; an employee outside the
    user's scope simply matches nothing. Deactivated employees are included
    only with ``inactive=1``, so the default list (and the dashboard counts
    that link here) shows the current team, as the training and goal lists do.
    """

    template_name = "coaching/record_list.html"
    context_object_name = "records"
    paginate_by = 25

    STATUSES = {
        "all": "All",
        "draft": "Drafts",
        "awaiting": "Awaiting acknowledgment",
        "acknowledged": "Acknowledged",
        "follow_up_due": "Follow-up due",
    }

    def get_queryset(self):
        records = CoachingRecord.objects.visible_to(self.request.user).select_related(
            "employee", "author"
        )
        status = self.request.GET.get("status")
        self.status = status if status in self.STATUSES else "all"
        if self.status == "draft":
            records = records.filter(status=CoachingRecord.Status.DRAFT)
        elif self.status == "awaiting":
            records = records.awaiting_acknowledgment()
        elif self.status == "acknowledged":
            records = records.filter(acknowledged_at__isnull=False)
        elif self.status == "follow_up_due":
            records = records.follow_up_due()
        params = self.request.GET
        self.include_inactive = params.get("inactive") == "1"
        if not self.include_inactive:
            records = records.filter(employee__is_active=True)
        self.employee_filter = None
        employee = params.get("employee", "")
        if employee.isdecimal():
            self.employee_filter = (
                visible_employees(self.request.user).filter(pk=employee).first()
            )
            records = records.filter(employee_id=employee)
        return records

    def paginate_queryset(self, queryset, page_size):
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        is_supervisor = self.request.profile.role == Profile.Role.SUPERVISOR
        statuses = {
            key: label
            for key, label in self.STATUSES.items()
            if is_supervisor or key != "draft"
        }
        query = self.request.GET.copy()
        query.pop("page", None)
        return super().get_context_data(
            status=self.status,
            status_options=statuses.items(),
            employee_filter=self.employee_filter,
            include_inactive=self.include_inactive,
            filter_query=query.urlencode(),
            can_manage=is_supervisor,
            **kwargs,
        )


class CoachingCreateView(SupervisorRequiredMixin, View):
    """Write a new record for one of the supervisor's active employees."""

    template_name = "coaching/record_form.html"

    def get(self, request, *args, **kwargs):
        initial = {}
        employee_pk = request.GET.get("employee")
        if employee_pk and employee_pk.isdigit():
            initial["employee"] = employee_pk
        form = CoachingRecordCreateForm(supervisor=request.user, initial=initial)
        return render(request, self.template_name, {"form": form, "record": None})

    def post(self, request, *args, **kwargs):
        form = CoachingRecordCreateForm(request.POST, supervisor=request.user)
        if form.is_valid():
            share = request.POST.get("action") == "share"
            try:
                record = services.create_record(
                    request.user, share=share, **form.cleaned_data
                )
            except ValidationError as error:
                add_validation_errors(form, error)
            else:
                messages.success(
                    request,
                    "Coaching record shared with the employee."
                    if share
                    else "Draft saved. The employee can't see it until you share it.",
                )
                return redirect("coaching:detail", pk=record.pk)
        return render(request, self.template_name, {"form": form, "record": None})


class CoachingDetailView(CoachingRecordMixin, View):
    def get(self, request, *args, **kwargs):
        record = self.get_record()
        is_supervisor = request.profile.role == Profile.Role.SUPERVISOR
        return render(
            request,
            "coaching/record_detail.html",
            {
                "record": record,
                "addenda": record.addenda.select_related("author"),
                "can_manage": is_supervisor,
                "addendum_form": AddendumForm(),
            },
        )


class CoachingEditView(CoachingRecordMixin, View):
    """The employee's current supervisor edits a record's content."""

    template_name = "coaching/record_form.html"

    def get_editable_record(self):
        record = self.get_record()
        require_supervisor(self.request)
        services.refuse_if_acknowledged(record)
        return record

    def get(self, request, *args, **kwargs):
        record = self.get_editable_record()
        form = CoachingRecordForm(instance=record)
        return render(request, self.template_name, {"form": form, "record": record})

    def post(self, request, *args, **kwargs):
        record = self.get_editable_record()
        form = CoachingRecordForm(request.POST, instance=record)
        if form.is_valid():
            try:
                services.update_record(record, **form.cleaned_data)
            except ValidationError as error:
                add_validation_errors(form, error)
            else:
                messages.success(request, "Coaching record updated.")
                return redirect("coaching:detail", pk=record.pk)
        return render(request, self.template_name, {"form": form, "record": record})


class CoachingDeleteView(CoachingRecordMixin, View):
    """The employee's current supervisor deletes a record."""

    def get_deletable_record(self):
        record = self.get_record()
        require_supervisor(self.request)
        services.refuse_if_acknowledged(record)
        return record

    def get(self, request, *args, **kwargs):
        record = self.get_deletable_record()
        return render(
            request, "coaching/record_confirm_delete.html", {"record": record}
        )

    def post(self, request, *args, **kwargs):
        record = self.get_deletable_record()
        employee = record.employee
        services.delete_record(record)
        messages.success(request, "Coaching record deleted.")
        return redirect(
            reverse("employees:detail", args=[employee.pk]) + "?tab=coaching"
        )


class CoachingShareView(CoachingRecordMixin, View):
    """Share a draft with the employee (POST only)."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        record = self.get_record()
        require_supervisor(request)
        services.share_record(record)
        messages.success(request, "Shared. The employee can now acknowledge it.")
        return redirect("coaching:detail", pk=record.pk)


def require_employee(request):
    """Raise PermissionDenied (403) unless the signed-in user is an employee."""
    if request.profile.role != Profile.Role.EMPLOYEE:
        raise PermissionDenied("Only the employee can acknowledge their record.")


class CoachingAcknowledgeView(CoachingRecordMixin, View):
    """The employee acknowledges their own shared record."""

    template_name = "coaching/record_acknowledge.html"

    def get_acknowledgeable_record(self):
        record = self.get_record()
        require_employee(self.request)
        services.refuse_unless_awaiting_acknowledgment(record)
        return record

    def get(self, request, *args, **kwargs):
        record = self.get_acknowledgeable_record()
        return render(
            request, self.template_name, {"record": record, "form": AcknowledgeForm()}
        )

    def post(self, request, *args, **kwargs):
        record = self.get_acknowledgeable_record()
        form = AcknowledgeForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"record": record, "form": form})
        services.acknowledge_record(record, form.cleaned_data["comment"])
        messages.success(request, "Thank you. Your acknowledgment has been recorded.")
        return redirect("coaching:detail", pk=record.pk)


class CoachingAddendumCreateView(CoachingRecordMixin, View):
    """The current supervisor adds an addendum to an acknowledged record."""

    template_name = "coaching/addendum_form.html"

    def get_record_for_addendum(self):
        record = self.get_record()
        require_supervisor(self.request)
        if not record.is_acknowledged:
            raise services.CoachingActionRefused(
                "Addenda are for acknowledged records."
            )
        return record

    def get(self, request, *args, **kwargs):
        record = self.get_record_for_addendum()
        return render(
            request, self.template_name, {"record": record, "form": AddendumForm()}
        )

    def post(self, request, *args, **kwargs):
        record = self.get_record_for_addendum()
        form = AddendumForm(request.POST)
        if form.is_valid():
            try:
                services.add_addendum(record, request.user, form.cleaned_data["text"])
            except ValidationError as error:
                add_validation_errors(form, error)
            else:
                messages.success(request, "Addendum added.")
                return redirect("coaching:detail", pk=record.pk)
        return render(request, self.template_name, {"record": record, "form": form})


class CoachingFollowUpCompleteView(CoachingRecordMixin, View):
    """The current supervisor marks a record's follow-up complete (POST only)."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        record = self.get_record()
        require_supervisor(request)
        services.complete_follow_up(record, request.user)
        messages.success(request, "Follow-up marked complete.")
        return redirect("coaching:detail", pk=record.pk)
