from django.views.generic import TemplateView

from accounts.mixins import ProfileRequiredMixin
from accounts.models import Profile

from . import queries


class HomeView(ProfileRequiredMixin, TemplateView):
    """The signed-in user's dashboard, by role. Every section comes from
    ``dashboard.queries``, which reuses the rules of the lists it links to."""

    def get_template_names(self):
        if self.request.profile.role == Profile.Role.SUPERVISOR:
            return ["dashboard/supervisor_home.html"]
        return ["dashboard/employee_home.html"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if self.request.profile.role == Profile.Role.SUPERVISOR:
            context["needs_attention"] = queries.needs_attention(user)
            context["this_week"] = queries.this_week(user)
            context["roster"] = queries.roster(user)
            context["drafts"] = queries.my_drafts(user)
        else:
            context["home"] = queries.employee_home(user)
        return context
