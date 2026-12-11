from django.urls import path

from . import views

app_name = "goals"

urlpatterns = [
    path("", views.GoalListView.as_view(), name="list"),
    path("new/", views.GoalCreateView.as_view(), name="new"),
    path("<int:pk>/", views.GoalDetailView.as_view(), name="detail"),
    path(
        "<int:pk>/updates/new/", views.GoalUpdateCreateView.as_view(), name="add_update"
    ),
    path("<int:pk>/complete/", views.GoalCompleteView.as_view(), name="complete"),
    path("<int:pk>/cancel/", views.GoalCancelView.as_view(), name="cancel"),
    path("<int:pk>/reopen/", views.GoalReopenView.as_view(), name="reopen"),
]
