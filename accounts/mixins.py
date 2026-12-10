from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied


class ProfileRequiredMixin(LoginRequiredMixin):
    """Require sign-in and a valid TeamTrack profile. Use on every app view.

    Anonymous users are redirected to login. Signed-in users with no profile,
    or a profile that breaks the role rules, get the friendly 403 page. Django
    admin doesn't use this mixin, so such users can still reach admin.

    On success, ``request.profile`` holds the user's profile.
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
        return super().dispatch(request, *args, **kwargs)
