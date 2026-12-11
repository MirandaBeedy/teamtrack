from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

from .models import Profile


class ProfileRequiredMixin(LoginRequiredMixin):
    """Require sign-in and a valid TeamTrack profile. Use on every app view.

    Anonymous users are redirected to login. Signed-in users with no profile,
    or a profile that breaks the role rules, get the friendly 403 page. Django
    admin doesn't use this mixin, so such users can still reach admin.

    On success, ``request.profile`` holds the user's profile, and
    ``check_access()`` runs for any extra rules a subclass adds.
    """

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        # A missing one-to-one raises RelatedObjectDoesNotExist, which is an
        # AttributeError, so getattr's default covers it.
        profile = getattr(request.user, "profile", None)
        if profile is None or not profile.has_valid_role():
            raise PermissionDenied("Your account has no valid TeamTrack profile.")
        request.profile = profile
        self.check_access(request)
        return super().dispatch(request, *args, **kwargs)

    def check_access(self, request):
        """Hook for subclasses: raise PermissionDenied to refuse with 403."""


def require_supervisor(request):
    """Raise PermissionDenied (403) unless the signed-in user is a supervisor."""
    if request.profile.role != Profile.Role.SUPERVISOR:
        raise PermissionDenied("Only supervisors can do this.")


class SupervisorRequiredMixin(ProfileRequiredMixin):
    """A supervisor-only page with no target record: employees get 403."""

    def check_access(self, request):
        require_supervisor(request)
