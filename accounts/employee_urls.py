from django.urls import path

from . import views

app_name = "employees"

urlpatterns = [
    path("", views.EmployeeListView.as_view(), name="list"),
    path("new/", views.EmployeeCreateView.as_view(), name="new"),
    path("<int:pk>/", views.EmployeeDetailView.as_view(), name="detail"),
    path(
        "<int:pk>/reset-password/",
        views.ResetPasswordView.as_view(),
        name="reset_password",
    ),
    path(
        "<int:pk>/deactivate/",
        views.DeactivateEmployeeView.as_view(),
        name="deactivate",
    ),
]
