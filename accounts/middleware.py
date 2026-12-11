from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """Send users holding a temporary password to the password-change page.

    While the signed-in user's profile has ``must_change_password`` set, every
    request (GET or POST, admin included) is redirected, except the
    password-change page itself and logout. Users without a profile pass
    through unchanged, so the Phase 1 profile guard still decides their access.
    Must come after AuthenticationMiddleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._must_change_password(request.user):
            change_url = reverse("accounts:password_change")
            exempt = {change_url, reverse("accounts:logout")}
            if request.path not in exempt:
                return redirect(change_url)
        return self.get_response(request)

    @staticmethod
    def _must_change_password(user):
        if not user.is_authenticated:
            return False
        profile = getattr(user, "profile", None)
        return profile is not None and profile.must_change_password
