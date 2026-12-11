from datetime import timedelta

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from conftest import make_assignment, make_course, make_user
from training.models import Course, TrainingAssignment

URL = reverse("training:assign")


def messages_of(response):
    return [str(message) for message in get_messages(response.wsgi_request)]


@pytest.fixture
def course(supervisor):
    return make_course(supervisor)


@pytest.fixture
def teammate(supervisor):
    return make_user(
        "emp-beta",
        Profile.Role.EMPLOYEE,
        supervisor=supervisor,
        first_name="Bea",
        last_name="Teammate",
    )


def post_data(course, employees, due_date=None):
    due_date = due_date or timezone.localdate() + timedelta(days=14)
    return {
        "course": course.pk,
        "employees": [employee.pk for employee in employees],
        "due_date": due_date.isoformat(),
    }


@pytest.mark.django_db
def test_assign_page_offers_only_the_supervisors_active_employees(
    client, supervisor, other_supervisor, employee, teammate, course
):
    outsider = make_user(
        "emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor
    )
    teammate.is_active = False
    teammate.save()
    client.force_login(supervisor)

    response = client.get(URL)

    assert response.status_code == 200
    offered = list(response.context["form"].fields["employees"].queryset)
    assert offered == [employee]
    assert outsider not in offered


@pytest.mark.django_db
def test_assign_page_prefills_course_and_employee(client, supervisor, employee, course):
    client.force_login(supervisor)

    response = client.get(f"{URL}?course={course.pk}&employee={employee.pk}")

    form = response.context["form"]
    assert str(form.initial["course"]) == str(course.pk)
    assert form.initial["employees"] == [str(employee.pk)]


@pytest.mark.django_db
def test_employees_cannot_assign_training(client, employee, course):
    client.force_login(employee)

    assert client.get(URL).status_code == 403
    assert client.post(URL, post_data(course, [employee])).status_code == 403
    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
def test_anonymous_users_are_sent_to_login(client):
    response = client.get(URL)

    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


@pytest.mark.django_db
def test_assigning_reports_who_was_assigned_and_who_was_skipped(
    client, supervisor, employee, teammate, course
):
    make_assignment(teammate, course, supervisor)
    client.force_login(supervisor)

    response = client.post(URL, post_data(course, [employee, teammate]))

    assert response.status_code == 302
    shown = messages_of(response)
    assert any("Assigned" in m and "1 employee:" in m for m in shown)
    assert any(
        "Skipped 1 employee" in m and "Bea Teammate" in m and "active" in m
        for m in shown
    )
    assert TrainingAssignment.objects.filter(employee=employee).count() == 1
    assert TrainingAssignment.objects.filter(employee=teammate).count() == 1


@pytest.mark.django_db
def test_due_date_today_is_allowed(client, supervisor, employee, course):
    client.force_login(supervisor)

    response = client.post(
        URL, post_data(course, [employee], due_date=timezone.localdate())
    )

    assert response.status_code == 302
    assert TrainingAssignment.objects.get().due_date == timezone.localdate()


@pytest.mark.django_db
def test_past_due_date_is_refused(client, supervisor, employee, course):
    client.force_login(supervisor)
    yesterday = timezone.localdate() - timedelta(days=1)

    response = client.post(URL, post_data(course, [employee], due_date=yesterday))

    assert response.status_code == 200
    assert response.context["form"].errors["due_date"] == [
        "The due date can't be in the past."
    ]
    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
def test_due_date_is_required(client, supervisor, employee, course):
    client.force_login(supervisor)
    data = post_data(course, [employee])
    data["due_date"] = ""

    response = client.post(URL, data)

    assert response.status_code == 200
    assert "due_date" in response.context["form"].errors
    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
def test_a_crafted_post_with_another_teams_employee_creates_nothing(
    client, supervisor, other_supervisor, employee, course
):
    outsider = make_user(
        "emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor
    )
    client.force_login(supervisor)

    response = client.post(URL, post_data(course, [employee, outsider]))

    assert response.status_code == 200
    assert "employees" in response.context["form"].errors
    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
def test_a_crafted_post_with_an_inactive_employee_creates_nothing(
    client, supervisor, employee, teammate, course
):
    teammate.is_active = False
    teammate.save()
    client.force_login(supervisor)

    response = client.post(URL, post_data(course, [employee, teammate]))

    assert response.status_code == 200
    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
def test_a_course_from_another_supervisor_can_be_assigned_in_the_app(
    client, supervisor, other_supervisor, employee
):
    shared = make_course(other_supervisor, title="Forklift Safety Refresher")
    client.force_login(supervisor)

    response = client.post(URL, post_data(shared, [employee]))

    assert response.status_code == 302
    assert TrainingAssignment.objects.get().course == shared


@pytest.mark.django_db
def test_course_detail_offers_assign_to_supervisors_only(
    client, supervisor, other_supervisor, employee, course
):
    assign_link = f"{URL}?course={course.pk}"
    detail = reverse("training:course_detail", args=[course.pk])

    client.force_login(other_supervisor)
    assert assign_link in client.get(detail).text
    client.force_login(employee)
    assert assign_link not in client.get(detail).text


@pytest.mark.django_db
def test_a_course_assigned_through_the_workflow_cannot_be_deleted(
    client, supervisor, employee, course
):
    client.force_login(supervisor)
    client.post(URL, post_data(course, [employee]))

    response = client.post(reverse("training:course_delete", args=[course.pk]))

    assert response.status_code == 302
    # The earlier "Assigned" message is still queued, so check the last one.
    assert messages_of(response)[-1] == (
        "This course has training assignments, so it can't be deleted."
    )
    assert Course.objects.filter(pk=course.pk).exists()
    assert TrainingAssignment.objects.filter(course=course).count() == 1
