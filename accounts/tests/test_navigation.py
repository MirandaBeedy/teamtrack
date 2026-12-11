import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_supervisor_navigation(client, supervisor):
    client.force_login(supervisor)

    text = client.get(reverse("dashboard:home")).text

    assert f'href="{reverse("employees:list")}"' in text
    assert f'href="{reverse("employees:new")}"' in text
    assert f'href="{reverse("accounts:password_change")}"' in text


@pytest.mark.django_db
def test_employee_navigation(client, employee):
    client.force_login(employee)

    text = client.get(reverse("dashboard:home")).text

    assert f'href="{reverse("employees:detail", args=[employee.pk])}"' in text
    assert f'href="{reverse("accounts:password_change")}"' in text
    assert f'href="{reverse("employees:list")}"' not in text
    assert f'href="{reverse("employees:new")}"' not in text
