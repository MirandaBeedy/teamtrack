from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("employees/", include("accounts.employee_urls")),
    path("coaching/", include("coaching.urls")),
    path("training/", include("training.urls")),
    path("goals/", include("goals.urls")),
    path("sessions/", include("scheduling.urls")),
    path("", include("dashboard.urls")),
]
