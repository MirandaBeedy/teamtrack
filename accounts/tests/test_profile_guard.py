import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import User


def user_without_profile():
    return User.objects.create_user(username="no-profile", password="x-pass-123")


def employee_whose_supervisor_was_demoted(supervisor, employee):
    # The employee's stored profile was valid when saved. Demoting the
    # supervisor (a raw update, as a careless script or shell session might
    # do) leaves it pointing at someone who is no longer a supervisor.
    Profile.objects.filter(user=supervisor).update(role=Profile.Role.EMPLOYEE)
    return employee


@pytest.mark.django_db
@pytest.mark.parametrize(
    "make_user",
    [
        pytest.param(lambda request: user_without_profile(), id="no-profile"),
        pytest.param(
            lambda request: employee_whose_supervisor_was_demoted(
                request.getfixturevalue("supervisor"),
                request.getfixturevalue("employee"),
            ),
            id="invalid-profile",
        ),
    ],
)
def test_user_without_valid_profile_gets_friendly_403_page(request, client, make_user):
    client.force_login(make_user(request))

    response = client.get(reverse("dashboard:home"))

    assert response.status_code == 403
    assert "contact an administrator" in response.text


@pytest.mark.django_db
@pytest.mark.parametrize("user_fixture", ["supervisor", "employee"])
def test_user_with_valid_profile_reaches_dashboard(request, client, user_fixture):
    client.force_login(request.getfixturevalue(user_fixture))

    response = client.get(reverse("dashboard:home"))

    assert response.status_code == 200


@pytest.mark.django_db
def test_anonymous_user_is_redirected_to_login(client):
    url = reverse("dashboard:home")

    response = client.get(url)

    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={url}"


@pytest.mark.django_db
def test_superuser_without_profile_can_still_use_admin(client):
    admin_user = User.objects.create_superuser(
        username="site-admin", password="x-pass-123"
    )
    client.force_login(admin_user)

    assert client.get(reverse("dashboard:home")).status_code == 403
    assert client.get(reverse("admin:index")).status_code == 200
