from django.views.generic import TemplateView

from accounts.mixins import ProfileRequiredMixin
from accounts.models import Profile


class HomeView(ProfileRequiredMixin, TemplateView):
    """The signed-in user's dashboard. Placeholder until Phase 10."""

    def get_template_names(self):
        if self.request.profile.role == Profile.Role.SUPERVISOR:
            return ["dashboard/supervisor_home.html"]
        return ["dashboard/employee_home.html"]
