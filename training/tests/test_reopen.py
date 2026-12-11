from datetime import timedelta

import pytest
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from conftest import make_assignment, make_course
from training.models import TrainingAssignment

DUE = timezone.localdate() + timedelta(days=14)


@pytest.mark.django_db
def test_reopening_into_a_duplicate_is_refused_with_a_message(
    client, supervisor, employee
):
    course = make_course(supervisor)
    completed_at = timezone.now()
    completed = make_assignment(
        employee,
        course,
        supervisor,
        completed_at=completed_at,
        completion_note="Finished the module.",
    )
    make_assignment(employee, course, supervisor)  # the active reassignment
    client.force_login(supervisor)
    # Show the response a browser would get instead of re-raising errors.
    client.raise_request_exception = False

    response = client.post(reverse("training:assignment_reopen", args=[completed.pk]))

    assert response.status_code == 302  # a redirect with a message, no error page
    text = " ".join(str(message) for message in get_messages(response.wsgi_request))
    assert "already has an active assignment" in text
    completed.refresh_from_db()
    assert completed.completed_at == completed_at
    assert completed.completion_note == "Finished the module."
    assert TrainingAssignment.objects.open().filter(employee=employee).count() == 1


@pytest.fixture
def course(supervisor):
    return make_course(supervisor)


def reopen_url(assignment):
    return reverse("training:assignment_reopen", args=[assignment.pk])


def completed_assignment(employee, course, supervisor, **fields):
    return make_assignment(
        employee,
        course,
        supervisor,
        completed_at=timezone.now(),
        completion_note="Finished the module.",
        **fields,
    )


@pytest.mark.django_db
def test_a_completed_assignment_is_reopened_and_keeps_its_details(
    client, supervisor, employee, course
):
    assignment = completed_assignment(employee, course, supervisor)
    before = TrainingAssignment.objects.values().get(pk=assignment.pk)
    client.force_login(supervisor)

    response = client.post(reopen_url(assignment))

    assert response.status_code == 302
    assert response.url == (
        reverse("employees:detail", args=[employee.pk]) + "?tab=training"
    )
    after = TrainingAssignment.objects.values().get(pk=assignment.pk)
    assert after["completed_at"] is None
    assert after["completion_note"] == ""
    # Everything else is exactly as it was.
    unchanged = {"completed_at", "completion_note"}
    assert {k: v for k, v in after.items() if k not in unchanged} == {
        k: v for k, v in before.items() if k not in unchanged
    }
    for name in ("assigned_by_id", "created_at", "employee_id", "course_id"):
        assert after[name] == before[name]


@pytest.mark.django_db
def test_reopening_with_a_past_due_date_makes_it_overdue(
    client, supervisor, employee, course
):
    past = timezone.localdate() - timedelta(days=5)
    assignment = completed_assignment(employee, course, supervisor, due_date=past)
    assert not assignment.is_overdue
    client.force_login(supervisor)

    client.post(reopen_url(assignment))

    assignment.refresh_from_db()
    assert assignment.due_date == past
    assert assignment.is_overdue
    assert TrainingAssignment.objects.overdue().filter(pk=assignment.pk).exists()


@pytest.mark.django_db
def test_a_failed_reopen_leaves_the_active_assignment_unchanged(
    client, supervisor, employee, course
):
    completed = completed_assignment(employee, course, supervisor)
    active = make_assignment(employee, course, supervisor)
    before = list(TrainingAssignment.objects.order_by("pk").values())
    client.force_login(supervisor)

    client.post(reopen_url(completed))

    assert list(TrainingAssignment.objects.order_by("pk").values()) == before
    active.refresh_from_db()
    assert active.completed_at is None


@pytest.mark.django_db
def test_reopening_an_open_assignment_is_refused(client, supervisor, employee, course):
    assignment = make_assignment(employee, course, supervisor)
    before = TrainingAssignment.objects.values().get(pk=assignment.pk)
    client.force_login(supervisor)

    response = client.post(reopen_url(assignment))

    assert response.status_code == 403
    assert TrainingAssignment.objects.values().get(pk=assignment.pk) == before


@pytest.mark.django_db
def test_an_employee_cannot_reopen_their_assignment(
    client, supervisor, employee, course
):
    assignment = completed_assignment(employee, course, supervisor)
    client.force_login(employee)

    response = client.post(reopen_url(assignment))

    assert response.status_code == 403
    assignment.refresh_from_db()
    assert assignment.completed_at is not None


@pytest.mark.django_db
def test_another_supervisor_cannot_reopen_and_gets_404(
    client, supervisor, other_supervisor, employee, course
):
    assignment = completed_assignment(employee, course, supervisor)
    client.force_login(other_supervisor)

    response = client.post(reopen_url(assignment))

    assert response.status_code == 404
    assignment.refresh_from_db()
    assert assignment.completed_at is not None


@pytest.mark.django_db
def test_reopen_requires_post(client, supervisor, employee, course):
    assignment = completed_assignment(employee, course, supervisor)
    client.force_login(supervisor)

    response = client.get(reopen_url(assignment))

    assert response.status_code == 405
    assignment.refresh_from_db()
    assert assignment.completed_at is not None


@pytest.mark.django_db
def test_a_database_level_reopen_conflict_is_handled(
    client, monkeypatch, supervisor, employee, course
):
    completed = completed_assignment(employee, course, supervisor)
    make_assignment(employee, course, supervisor)
    # Skip validation's check so the database constraint is what refuses it.
    monkeypatch.setattr(
        TrainingAssignment, "validate_constraints", lambda self, exclude=None: None
    )
    client.force_login(supervisor)

    response = client.post(reopen_url(completed))

    assert response.status_code == 302
    text = " ".join(str(m) for m in get_messages(response.wsgi_request))
    assert "already has an active assignment" in text
    completed.refresh_from_db()
    assert completed.completed_at is not None


@pytest.mark.django_db
def test_unrelated_validation_errors_are_not_reported_as_duplicates(
    monkeypatch, supervisor, employee, course
):
    from training import services

    assignment = completed_assignment(employee, course, supervisor)

    def broken_clean(self, *args, **kwargs):
        raise ValidationError({"due_date": "Something else is wrong."})

    monkeypatch.setattr(TrainingAssignment, "full_clean", broken_clean)

    with pytest.raises(ValidationError) as caught:
        services.reopen_assignment(assignment)
    assert not isinstance(caught.value, services.AssignmentConflict)
    assert caught.value.message_dict == {"due_date": ["Something else is wrong."]}


@pytest.mark.django_db
def test_unrelated_database_errors_are_not_reported_as_duplicates(
    monkeypatch, supervisor, employee, course
):
    from django.db import IntegrityError

    from training import services

    def failing_save(self, *args, **kwargs):
        raise IntegrityError("NOT NULL constraint failed: something_else")

    monkeypatch.setattr(TrainingAssignment, "save", failing_save)

    with pytest.raises(IntegrityError):
        services.assign_course(supervisor, course, [employee], DUE)
