from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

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

    @admin.display(description="Role", ordering="profile__role")
    def role(self, user):
        profile = getattr(user, "profile", None)
        return profile.get_role_display() if profile else "No profile"

    @admin.display(description="Supervisor", ordering="profile__supervisor")
    def supervisor(self, user):
        profile = getattr(user, "profile", None)
        return profile.supervisor if profile and profile.supervisor else "—"
