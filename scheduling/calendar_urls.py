from django.urls import path

from . import calendar_views

app_name = "calendar"

urlpatterns = [
    path("", calendar_views.AgendaView.as_view(), name="agenda"),
    path(
        "month/<int:year>/<int:month>/",
        calendar_views.MonthView.as_view(),
        name="month",
    ),
]
