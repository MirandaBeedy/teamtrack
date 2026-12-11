from django.urls import path

from . import views

app_name = "training"

urlpatterns = [
    path("courses/", views.CourseListView.as_view(), name="course_list"),
    path("courses/new/", views.CourseCreateView.as_view(), name="course_new"),
    path("courses/<int:pk>/", views.CourseDetailView.as_view(), name="course_detail"),
    path("courses/<int:pk>/edit/", views.CourseEditView.as_view(), name="course_edit"),
    path(
        "courses/<int:pk>/delete/",
        views.CourseDeleteView.as_view(),
        name="course_delete",
    ),
    path(
        "courses/<int:pk>/material/",
        views.CourseMaterialDownloadView.as_view(),
        name="course_material",
    ),
    path("assign/", views.AssignCourseView.as_view(), name="assign"),
    path("assignments/", views.AssignmentListView.as_view(), name="assignment_list"),
    path(
        "assignments/<int:pk>/complete/",
        views.AssignmentCompleteView.as_view(),
        name="assignment_complete",
    ),
    path(
        "assignments/<int:pk>/reopen/",
        views.AssignmentReopenView.as_view(),
        name="assignment_reopen",
    ),
]
