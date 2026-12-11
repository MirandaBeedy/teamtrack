import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import User


@pytest.mark.django_db
def test_temporary_password_forces_a_change_before_anything_else(client, employee):
    Profile.objects.filter(user=employee).update(must_change_password=True)
    client.force_login(employee)
    change_url = reverse("accounts:password_change")

    # Every app page sends the user to the password-change page first.
    for url in [
        reverse("dashboard:home"),
        reverse("employees:detail", args=[employee.pk]),
    ]:
        response = client.get(url)
        assert response.status_code == 302, url
        assert response.url == change_url, url

    # The password-change page itself is reachable.
    assert client.get(change_url).status_code == 200

    # Choosing a new password clears the flag and keeps the user signed in.
    response = client.post(
        change_url,
        {
            "old_password": "emp-alpha-pass-123",
            "new_password1": "a-Fresh-choice-91",
            "new_password2": "a-Fresh-choice-91",
        },
    )
    assert response.status_code == 302
    employee.profile.refresh_from_db()
    assert employee.profile.must_change_password is False
    assert client.get(reverse("dashboard:home")).status_code == 200


@pytest.mark.django_db
def test_user_with_temporary_password_can_still_sign_out(client, employee):
    Profile.objects.filter(user=employee).update(must_change_password=True)
    client.force_login(employee)

    response = client.post(reverse("accounts:logout"))

    assert response.status_code == 302
    assert response.url == reverse("accounts:login")
    assert "_auth_user_id" not in client.session


def flag(user):
    Profile.objects.filter(user=user).update(must_change_password=True)


@pytest.mark.django_db
def test_failed_password_change_keeps_the_flag_and_the_old_password(client, employee):
    flag(employee)
    client.force_login(employee)

    response = client.post(
        reverse("accounts:password_change"),
        {
            "old_password": "wrong-old-password",
            "new_password1": "a-Fresh-choice-91",
            "new_password2": "a-Fresh-choice-91",
        },
    )

    assert response.status_code == 200  # form redisplayed with errors
    employee.refresh_from_db()
    assert employee.profile.must_change_password is True
    assert employee.check_password("emp-alpha-pass-123")
    assert client.get(reverse("dashboard:home")).status_code == 302


@pytest.mark.django_db
def test_successful_password_change_invalidates_the_old_password(client, employee):
    flag(employee)
    client.force_login(employee)

    client.post(
        reverse("accounts:password_change"),
        {
            "old_password": "emp-alpha-pass-123",
            "new_password1": "a-Fresh-choice-91",
            "new_password2": "a-Fresh-choice-91",
        },
    )

    employee.refresh_from_db()
    assert not employee.check_password("emp-alpha-pass-123")
    assert employee.check_password("a-Fresh-choice-91")
    client.logout()
    assert not client.login(username="emp-alpha", password="emp-alpha-pass-123")
    assert client.login(username="emp-alpha", password="a-Fresh-choice-91")


@pytest.mark.django_db
@pytest.mark.parametrize("user_fixture", ["supervisor", "employee"])
def test_users_without_the_flag_use_the_app_normally(request, client, user_fixture):
    user = request.getfixturevalue(user_fixture)
    client.force_login(user)

    assert client.get(reverse("dashboard:home")).status_code == 200
    assert client.get(reverse("accounts:password_change")).status_code == 200


@pytest.mark.django_db
def test_users_without_a_profile_keep_phase_1_access(client):
    admin_user = User.objects.create_superuser(
        username="site-admin", password="x-pass-123"
    )
    client.force_login(admin_user)

    assert client.get(reverse("dashboard:home")).status_code == 403
    assert client.get(reverse("admin:index")).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize(
    "url_name", ["dashboard:home", "employees:detail", "admin:index"]
)
def test_flag_blocks_get_and_post_to_app_and_admin(client, employee, method, url_name):
    # Staff status proves admin is not exempt; it changes nothing else here.
    User.objects.filter(pk=employee.pk).update(is_staff=True, is_superuser=True)
    flag(employee)
    client.force_login(employee)
    args = [employee.pk] if url_name == "employees:detail" else []

    response = getattr(client, method)(reverse(url_name, args=args))

    assert response.status_code == 302
    assert response.url == reverse("accounts:password_change")
