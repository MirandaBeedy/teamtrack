import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_supervisor_sees_supervisor_dashboard(client, supervisor):
    client.force_login(supervisor)

    response = client.get(reverse("dashboard:home"))

    assert "dashboard/supervisor_home.html" in [t.name for t in response.templates]
    assert "Supervisor dashboard" in response.text


@pytest.mark.django_db
def test_employee_sees_employee_dashboard(client, employee):
    client.force_login(employee)

    response = client.get(reverse("dashboard:home"))

    assert "dashboard/employee_home.html" in [t.name for t in response.templates]
    assert "My dashboard" in response.text
