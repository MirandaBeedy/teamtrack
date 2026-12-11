from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.cache import patch_cache_control
from django.views import View
from django.views.generic import ListView

from accounts.mixins import ProfileRequiredMixin, SupervisorRequiredMixin
from accounts.models import Profile

from . import services
from .forms import CourseForm
from .models import Course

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
        return render(
            request,
            "training/course_detail.html",
            {
                "course": course,
                "can_change": request.profile.role == Profile.Role.SUPERVISOR
                and course.created_by_id == request.user.pk,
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
