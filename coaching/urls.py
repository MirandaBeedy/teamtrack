from django.urls import path

from . import views

app_name = "coaching"

urlpatterns = [
    path("", views.CoachingListView.as_view(), name="list"),
    path("new/", views.CoachingCreateView.as_view(), name="new"),
    path("<int:pk>/", views.CoachingDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.CoachingEditView.as_view(), name="edit"),
    path("<int:pk>/delete/", views.CoachingDeleteView.as_view(), name="delete"),
    path("<int:pk>/share/", views.CoachingShareView.as_view(), name="share"),
    path(
        "<int:pk>/acknowledge/",
        views.CoachingAcknowledgeView.as_view(),
        name="acknowledge",
    ),
    path(
        "<int:pk>/addenda/new/",
        views.CoachingAddendumCreateView.as_view(),
        name="add_addendum",
    ),
    path(
        "<int:pk>/follow-up/complete/",
        views.CoachingFollowUpCompleteView.as_view(),
        name="complete_follow_up",
    ),
]
