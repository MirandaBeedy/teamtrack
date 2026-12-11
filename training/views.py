from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import patch_cache_control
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
from .forms import AssignCourseForm, CompleteAssignmentForm, CourseForm
from .models import Course, TrainingAssignment

COURSES_PER_PAGE = 25


class CourseListView(ProfileRequiredMixin, ListView):
    """The shared course catalog. Every user with a valid profile can read it."""

    template_name = "training/course_list.html"
    context_object_name = "courses"
    paginate_by = COURSES_PER_PAGE
    queryset = Course.objects.select_related("created_by")

    def paginate_queryset(self, queryset, page_size):
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            can_create=self.request.profile.role == Profile.Role.SUPERVISOR,
            **kwargs,
        )


class CourseMixin(ProfileRequiredMixin):
    def get_course(self):
        return get_object_or_404(
            Course.objects.select_related("created_by"), pk=self.kwargs["pk"]
        )


class CourseDetailView(CourseMixin, View):
    def get(self, request, *args, **kwargs):
        course = self.get_course()
        is_supervisor = request.profile.role == Profile.Role.SUPERVISOR
        return render(
            request,
            "training/course_detail.html",
            {
                "course": course,
                "can_assign": is_supervisor,
                "can_change": is_supervisor and course.created_by_id == request.user.pk,
            },
        )


class CourseCreateView(SupervisorRequiredMixin, View):
    """A supervisor adds a course to the shared catalog."""

    template_name = "training/course_form.html"

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, {"form": CourseForm()})

    def post(self, request, *args, **kwargs):
        form = CourseForm(request.POST, request.FILES)
        if form.is_valid():
            course = services.save_course(form.instance, creator=request.user)
            messages.success(request, "Course added to the catalog.")
            return redirect("training:course_detail", pk=course.pk)
        return render(request, self.template_name, {"form": form})


class CourseEditView(CourseMixin, View):
    """The course's creator edits it."""

    template_name = "training/course_form.html"

    def get_editable_course(self):
        course = self.get_course()
        services.refuse_unless_creator(course, self.request.user)
        return course

    def get(self, request, *args, **kwargs):
        course = self.get_editable_course()
        form = CourseForm(instance=course)
        return render(request, self.template_name, {"form": form, "course": course})

    def post(self, request, *args, **kwargs):
        course = self.get_editable_course()
        form = CourseForm(request.POST, request.FILES, instance=course)
        if form.is_valid():
            services.save_course(form.instance)
            messages.success(request, "Course updated.")
            return redirect("training:course_detail", pk=course.pk)
        return render(request, self.template_name, {"form": form, "course": course})


class CourseDeleteView(CourseMixin, View):
    """The course's creator deletes it, unless assignments protect it."""

    def get_deletable_course(self):
        course = self.get_course()
        services.refuse_unless_creator(course, self.request.user)
        return course

    def get(self, request, *args, **kwargs):
        course = self.get_deletable_course()
        return render(
            request, "training/course_confirm_delete.html", {"course": course}
        )

    def post(self, request, *args, **kwargs):
        course = self.get_deletable_course()
        try:
            services.delete_course(course)
        except services.CourseInUse as error:
            messages.error(request, str(error))
            return redirect("training:course_detail", pk=course.pk)
        messages.success(request, "Course deleted.")
        return redirect("training:course_list")


class CourseMaterialDownloadView(ProfileRequiredMixin, View):
    """Download a course's material file from private storage.

    Requires sign-in (anonymous users go to login) and a valid profile (403
    otherwise). The file is always sent as an attachment, never shown inline,
    so an uploaded document can't run in the browser. It is marked private
    and not stored by caches, and the browser must not guess its type.
    """

    def get(self, request, *args, **kwargs):
        course = get_object_or_404(Course, pk=self.kwargs["pk"])
        if not course.material:
            raise Http404("This course has no material file.")
        try:
            stored = course.material.open("rb")
        except FileNotFoundError as error:
            raise Http404("The material file is missing.") from error
        # FileResponse closes the file itself once the response is sent.
        response = FileResponse(
            stored, as_attachment=True, filename=course.material_filename
        )
        patch_cache_control(response, private=True, no_store=True)
        response["X-Content-Type-Options"] = "nosniff"
        return response


class AssignmentMixin(ProfileRequiredMixin):
    """Looks up the assignment in the user's scope: out of scope returns 404."""

    def get_assignment(self):
        return get_object_or_404(
            TrainingAssignment.objects.visible_to(self.request.user).select_related(
                "employee", "course"
            ),
            pk=self.kwargs["pk"],
        )


def _names(users):
    return ", ".join(user.get_full_name() or user.username for user in users)


class AssignCourseView(SupervisorRequiredMixin, View):
    """Assign a course to several of the supervisor's employees at once."""

    template_name = "training/assign_form.html"

    def get(self, request, *args, **kwargs):
        # Optional prefills from links (course page, employee profile). The
        # form only offers the supervisor's own employees, so a foreign pk
        # is simply not shown as chosen.
        initial = {}
        course = request.GET.get("course", "")
        if course.isdigit():
            initial["course"] = course
        employee = request.GET.get("employee", "")
        if employee.isdigit():
            initial["employees"] = [employee]
        form = AssignCourseForm(supervisor=request.user, initial=initial)
        return render(request, self.template_name, {"form": form})

    def post(self, request, *args, **kwargs):
        form = AssignCourseForm(request.POST, supervisor=request.user)
        if form.is_valid():
            data = form.cleaned_data
            try:
                result = services.assign_course(
                    request.user, data["course"], data["employees"], data["due_date"]
                )
            except ValidationError as error:
                for field, field_errors in error.message_dict.items():
                    target = field if field in form.fields else None
                    for message in field_errors:
                        form.add_error(target, message)
            except services.AssignmentConflict as error:
                form.add_error(None, str(error))
            else:
                course = data["course"]
                if result.assigned:
                    messages.success(
                        request,
                        f"Assigned “{course}” to {len(result.assigned)} "
                        f"employee{'s' if len(result.assigned) != 1 else ''}: "
                        f"{_names(result.assigned)}.",
                    )
                if result.skipped:
                    messages.warning(
                        request,
                        f"Skipped {len(result.skipped)} "
                        f"employee{'s' if len(result.skipped) != 1 else ''} who "
                        f"already have an active assignment of “{course}”: "
                        f"{_names(result.skipped)}.",
                    )
                return redirect(
                    reverse("training:assignment_list")
                    + f"?course={course.pk}&status=open"
                )
        return render(request, self.template_name, {"form": form})


class AssignmentListView(ProfileRequiredMixin, ListView):
    """Assignments in the user's scope, filtered by query parameters.

    ``status`` is open (default), overdue, completed or all. ``employee``
    and ``course`` narrow the list; an employee outside the user's scope
    simply matches nothing. Deactivated employees are included only with
    ``inactive=1``, so the default list (and the dashboard counts that link
    here) shows the current team.
    """

    template_name = "training/assignment_list.html"
    context_object_name = "assignments"
    paginate_by = 25

    STATUSES = {
        "open": "Open",
        "overdue": "Overdue",
        "completed": "Completed",
        "all": "All",
    }

    def get_queryset(self):
        assignments = TrainingAssignment.objects.visible_to(
            self.request.user
        ).select_related("employee", "employee__profile", "course", "assigned_by")
        params = self.request.GET
        status = params.get("status")
        self.status = status if status in self.STATUSES else "open"
        if self.status == "open":
            assignments = assignments.open()
        elif self.status == "overdue":
            assignments = assignments.overdue()
        elif self.status == "completed":
            assignments = assignments.completed().order_by("-completed_at", "-pk")
        self.include_inactive = params.get("inactive") == "1"
        if not self.include_inactive:
            assignments = assignments.filter(employee__is_active=True)
        self.employee_filter = None
        employee = params.get("employee", "")
        if employee.isdigit():
            self.employee_filter = (
                visible_employees(self.request.user).filter(pk=employee).first()
            )
            assignments = assignments.filter(employee_id=employee)
        self.course_filter = None
        course = params.get("course", "")
        if course.isdigit():
            self.course_filter = Course.objects.filter(pk=course).first()
            assignments = assignments.filter(course_id=course)
        return assignments

    def paginate_queryset(self, queryset, page_size):
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        is_supervisor = self.request.profile.role == Profile.Role.SUPERVISOR
        query = self.request.GET.copy()
        query.pop("page", None)
        return super().get_context_data(
            status=self.status,
            status_options=self.STATUSES.items(),
            employee_filter=self.employee_filter,
            course_filter=self.course_filter,
            include_inactive=self.include_inactive,
            filter_query=query.urlencode(),
            can_manage=is_supervisor,
            **kwargs,
        )


class AssignmentCompleteView(AssignmentMixin, View):
    """The assigned employee marks their own assignment complete."""

    template_name = "training/assignment_complete.html"

    def get_completable_assignment(self):
        assignment = self.get_assignment()
        if assignment.employee_id != self.request.user.pk:
            raise PermissionDenied(
                "Only the assigned employee can complete this training."
            )
        if assignment.is_complete:
            raise services.AssignmentActionRefused(
                "This assignment is already complete."
            )
        return assignment

    def get(self, request, *args, **kwargs):
        assignment = self.get_completable_assignment()
        return render(
            request,
            self.template_name,
            {"assignment": assignment, "form": CompleteAssignmentForm()},
        )

    def post(self, request, *args, **kwargs):
        assignment = self.get_completable_assignment()
        form = CompleteAssignmentForm(request.POST)
        if not form.is_valid():
            return render(
                request, self.template_name, {"assignment": assignment, "form": form}
            )
        services.complete_assignment(
            assignment, request.user, form.cleaned_data["note"]
        )
        messages.success(request, f"Marked “{assignment.course}” complete.")
        return redirect(reverse("training:assignment_list") + "?status=completed")


class AssignmentReopenView(AssignmentMixin, View):
    """The employee's current supervisor reopens a completed assignment."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        assignment = self.get_assignment()
        require_supervisor(request)
        try:
            services.reopen_assignment(assignment)
        except services.AssignmentConflict as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Reopened “{assignment.course}”.")
        return redirect(
            reverse("employees:detail", args=[assignment.employee_id]) + "?tab=training"
        )
