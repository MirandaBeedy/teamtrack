import pytest
from django.urls import reverse

from conftest import User


@pytest.mark.django_db
@pytest.mark.parametrize("user_fixture", ["supervisor", "employee"])
def test_login_lands_on_dashboard(request, client, user_fixture):
    user = request.getfixturevalue(user_fixture)

    response = client.post(
        reverse("accounts:login"),
        {"username": user.username, "password": f"{user.username}-pass-123"},
    )

    assert response.status_code == 302
    assert response.url == reverse("dashboard:home") == "/"


@pytest.mark.django_db
def test_login_with_wrong_password_shows_error(client, employee):
    response = client.post(
        reverse("accounts:login"),
        {"username": employee.username, "password": "wrong-password"},
    )

    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_login_page_is_styled_with_base_layout(client):
    response = client.get(reverse("accounts:login"))

    assert response.status_code == 200
    assert 'data-theme="corporate"' in response.text


@pytest.mark.django_db
def test_logout_rejects_get(client, employee):
    client.force_login(employee)

    response = client.get(reverse("accounts:logout"))

    assert response.status_code == 405
    assert "_auth_user_id" in client.session


@pytest.mark.django_db
def test_logout_by_post_ends_session_and_returns_to_login(client, employee):
    client.force_login(employee)

    response = client.post(reverse("accounts:logout"))

    assert response.status_code == 302
    assert response.url == reverse("accounts:login")
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_inactive_user_cannot_log_in(client, employee):
    User.objects.filter(pk=employee.pk).update(is_active=False)

    client.post(
        reverse("accounts:login"),
        {"username": employee.username, "password": f"{employee.username}-pass-123"},
    )

    assert "_auth_user_id" not in client.session
