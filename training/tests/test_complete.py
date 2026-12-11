import pytest
from django.urls import reverse

from accounts.models import Profile
from conftest import make_assignment, make_course, make_user
from training.models import TrainingAssignment


@pytest.fixture
def assignment(supervisor, employee):
    return make_assignment(employee, make_course(supervisor), supervisor)


def complete_url(assignment):
    return reverse("training:assignment_complete", args=[assignment.pk])


@pytest.mark.django_db
def test_employee_completes_their_assignment_with_a_note(client, employee, assignment):
    client.force_login(employee)

    page = client.get(complete_url(assignment))
    response = client.post(complete_url(assignment), {"note": "  Done, thanks. "})

    assert page.status_code == 200
    assert response.status_code == 302
    assignment.refresh_from_db()
    assert assignment.completed_at is not None
    assert assignment.completion_note == "Done, thanks."
    assert not assignment.is_overdue


@pytest.mark.django_db
def test_the_note_is_optional(client, employee, assignment):
    client.force_login(employee)

    client.post(complete_url(assignment), {"note": ""})

    assignment.refresh_from_db()
    assert assignment.completed_at is not None
    assert assignment.completion_note == ""


@pytest.mark.django_db
def test_a_repeated_completion_does_not_overwrite_the_first(
    client, employee, assignment
):
    client.force_login(employee)
    client.post(complete_url(assignment), {"note": "First."})
    assignment.refresh_from_db()
    first = (assignment.completed_at, assignment.completion_note)

    page = client.get(complete_url(assignment))
    again = client.post(complete_url(assignment), {"note": "Second."})

    assert page.status_code == 403
    assert again.status_code == 403
    assignment.refresh_from_db()
    assert (assignment.completed_at, assignment.completion_note) == first


@pytest.mark.django_db
def test_supervisors_cannot_complete_for_an_employee(client, supervisor, assignment):
    client.force_login(supervisor)

    assert client.get(complete_url(assignment)).status_code == 403
    assert client.post(complete_url(assignment), {"note": "x"}).status_code == 403
    assignment.refresh_from_db()
    assert assignment.completed_at is None


@pytest.mark.django_db
def test_another_employee_cannot_complete_it_and_gets_404(
    client, supervisor, assignment
):
    teammate = make_user("emp-beta", Profile.Role.EMPLOYEE, supervisor=supervisor)
    client.force_login(teammate)

    assert client.post(complete_url(assignment), {"note": "x"}).status_code == 404
    assignment.refresh_from_db()
    assert assignment.completed_at is None


@pytest.mark.django_db
def test_the_service_refuses_anyone_but_the_assignee(supervisor, assignment):
    from training import services

    with pytest.raises(services.AssignmentActionRefused):
        services.complete_assignment(assignment, supervisor, "x")
    assert TrainingAssignment.objects.get(pk=assignment.pk).completed_at is None
