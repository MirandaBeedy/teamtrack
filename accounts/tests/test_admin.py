import pytest
from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse

from accounts.admin import ProfileInline
from accounts.models import Profile
from conftest import User


@pytest.fixture
def site_admin(db):
    return User.objects.create_superuser(username="site-admin", password="x-pass-123")


def profile_formset(site_admin, user, data=None):
    request = RequestFactory().post("/") if data else RequestFactory().get("/")
    request.user = site_admin
    inline = ProfileInline(User, admin.site)
    FormSet = inline.get_formset(request, user)
    return FormSet(data=data, instance=user, prefix="profile")


def inline_data(user, **overrides):
    profile = user.profile
    data = {
        "profile-TOTAL_FORMS": "1",
        "profile-INITIAL_FORMS": "1",
        "profile-MIN_NUM_FORMS": "0",
        "profile-MAX_NUM_FORMS": "1",
        "profile-0-id": str(profile.pk),
        "profile-0-user": str(user.pk),
        "profile-0-role": profile.role,
        "profile-0-supervisor": str(profile.supervisor_id or ""),
        "profile-0-employee_id": profile.employee_id,
        "profile-0-job_title": profile.job_title,
        "profile-0-department": profile.department,
        "profile-0-hire_date": "",
    }
    data.update({f"profile-0-{key}": value for key, value in overrides.items()})
    return data


@pytest.mark.django_db
def test_user_admin_page_shows_profile_inline(client, site_admin, employee):
    client.force_login(site_admin)

    response = client.get(reverse("admin:auth_user_change", args=[employee.pk]))

    assert response.status_code == 200
    assert "TeamTrack profile" in response.text
    assert 'name="profile-0-employee_id"' in response.text


@pytest.mark.django_db
def test_supervisor_dropdown_lists_only_supervisors(
    site_admin, supervisor, other_supervisor, employee
):
    formset = profile_formset(site_admin, employee)

    choices = set(formset.forms[0].fields["supervisor"].queryset)

    assert choices == {supervisor, other_supervisor}


@pytest.mark.django_db
def test_admin_inline_rejects_employee_without_supervisor(site_admin, employee):
    formset = profile_formset(
        site_admin, employee, inline_data(employee, supervisor="")
    )

    assert not formset.is_valid()
    assert formset.forms[0].errors["supervisor"] == [
        "An employee must have a supervisor."
    ]


@pytest.mark.django_db
def test_admin_inline_rejects_supervisor_with_supervisor(
    site_admin, supervisor, other_supervisor
):
    formset = profile_formset(
        site_admin,
        supervisor,
        inline_data(supervisor, supervisor=str(other_supervisor.pk)),
    )

    assert not formset.is_valid()
    assert formset.forms[0].errors["supervisor"] == [
        "A supervisor can't have a supervisor."
    ]


@pytest.mark.django_db
def test_admin_inline_saves_a_supervisor_change(site_admin, other_supervisor, employee):
    formset = profile_formset(
        site_admin,
        employee,
        inline_data(employee, supervisor=str(other_supervisor.pk)),
    )

    assert formset.is_valid(), formset.errors
    formset.save()

    assert Profile.objects.get(user=employee).supervisor == other_supervisor


@pytest.mark.django_db
def test_supervisor_dropdown_has_no_add_change_or_delete_shortcuts(
    client, site_admin, employee
):
    client.force_login(site_admin)

    response = client.get(reverse("admin:auth_user_change", args=[employee.pk]))

    for action in ("add", "change", "delete"):
        assert f'id="{action}_id_profile-0-supervisor"' not in response.text
