from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from . import services
from .models import Profile

User = get_user_model()


class ProfileInline(admin.StackedInline):
    """Edit the TeamTrack profile on the user page.

    The supervisor dropdown lists only supervisor accounts (the field's
    limit_choices_to), and the inline form runs Profile's model validation,
    so invalid role assignments are rejected here too.
    """

    model = Profile
    fk_name = "user"
    can_delete = False
    max_num = 1
    verbose_name = verbose_name_plural = "TeamTrack profile"
    fields = [
        "role",
        "supervisor",
        "employee_id",
        "job_title",
        "department",
        "hire_date",
        "must_change_password",
    ]

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "supervisor":
            # Choose an existing supervisor only: no add, edit or delete
            # shortcuts to other user accounts from this dropdown.
            widget = formfield.widget
            widget.can_add_related = False
            widget.can_change_related = False
            widget.can_delete_related = False
            widget.can_view_related = False
        return formfield


admin.site.unregister(User)


@admin.register(User)
class TeamTrackUserAdmin(UserAdmin):
    inlines = [ProfileInline]
    list_display = [
        "username",
        "first_name",
        "last_name",
        "role",
        "supervisor",
        "is_active",
        "is_staff",
    ]
    list_filter = ["profile__role", "is_active", "is_staff", "is_superuser"]
    list_select_related = ["profile", "profile__supervisor"]

    def save_model(self, request, obj, form, change):
        # The form has already applied its changes to ``obj``, so read the
        # stored supervisor and active status before anything is written.
        obj._previous_supervisor_id = (
            Profile.objects.filter(user_id=obj.pk)
            .values_list("supervisor_id", flat=True)
            .first()
        )
        obj._was_active = (
            User.objects.filter(pk=obj.pk).values_list("is_active", flat=True).first()
        )
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        """Save the profile inline, then run the session cleanup it calls for.

        - Deactivation (active unticked) ends the user's sign-in sessions and
          takes them off every future session, whoever owns it. That also
          covers a supervisor change saved at the same time.
        - A supervisor change alone takes them off the previous supervisor's
          future sessions only.
        - Anything else (including reactivation) touches no sessions.

        Admin's change view runs in one transaction, so these changes and the
        cleanup are saved together or not at all.
        """
        super().save_related(request, form, formsets, change)
        user = form.instance
        if getattr(user, "_was_active", None) and not user.is_active:
            services.end_access(user)
            return
        previous_id = getattr(user, "_previous_supervisor_id", None)
        profile = Profile.objects.filter(user=user).first()
        if (
            profile is not None
            and previous_id is not None
            and profile.supervisor_id != previous_id
        ):
            services.remove_from_future_sessions(
                user, supervisor=User.objects.get(pk=previous_id)
            )

    @admin.display(description="Role", ordering="profile__role")
    def role(self, user):
        profile = getattr(user, "profile", None)
        return profile.get_role_display() if profile else "No profile"

    @admin.display(description="Supervisor", ordering="profile__supervisor")
    def supervisor(self, user):
        profile = getattr(user, "profile", None)
        return profile.supervisor if profile and profile.supervisor else "—"
