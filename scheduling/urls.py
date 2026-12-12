from django.urls import path

from . import views

app_name = "scheduling"

urlpatterns = [
    path("", views.SessionListView.as_view(), name="list"),
    path("new/", views.SessionCreateView.as_view(), name="new"),
    path("<int:pk>/", views.SessionDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.SessionEditView.as_view(), name="edit"),
    path("<int:pk>/cancel/", views.SessionCancelView.as_view(), name="cancel"),
    path(
        "<int:pk>/attendance/",
        views.SessionAttendanceView.as_view(),
        name="attendance",
    ),
]
