from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from accounts.models import Profile
from conftest import make_assignment, make_course, make_user
from training import services
from training.models import TrainingAssignment


@pytest.mark.django_db
def test_bulk_assign_skips_and_reports_employees_with_an_active_assignment(
    supervisor, employee
):
    course = make_course(supervisor)
    teammate = make_user("emp-beta", Profile.Role.EMPLOYEE, supervisor=supervisor)
    newcomer = make_user("emp-gamma", Profile.Role.EMPLOYEE, supervisor=supervisor)
    original_due = timezone.localdate() + timedelta(days=3)
    existing = make_assignment(teammate, course, supervisor, due_date=original_due)
    due_date = timezone.localdate() + timedelta(days=21)

    result = services.assign_course(
        supervisor, course, [employee, teammate, newcomer], due_date
    )

    assert result.assigned == [employee, newcomer]
    assert result.skipped == [teammate]
    created = TrainingAssignment.objects.filter(course=course).exclude(pk=existing.pk)
    assert sorted(created.values_list("employee", flat=True)) == sorted(
        [employee.pk, newcomer.pk]
    )
    for assignment in created:
        assert assignment.due_date == due_date
        assert assignment.assigned_by == supervisor
        assert assignment.completed_at is None
    # The skipped employee's existing assignment is left exactly as it was.
    existing.refresh_from_db()
    assert existing.due_date == original_due
    assert TrainingAssignment.objects.filter(employee=teammate).count() == 1


DUE = timezone.localdate() + timedelta(days=14)


@pytest.fixture
def course(supervisor):
    return make_course(supervisor)


@pytest.fixture
def teammate(supervisor):
    return make_user("emp-beta", Profile.Role.EMPLOYEE, supervisor=supervisor)


@pytest.mark.django_db
def test_an_employee_on_another_team_rejects_the_whole_request(
    supervisor, other_supervisor, employee, teammate, course
):
    outsider = make_user(
        "emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor
    )

    with pytest.raises(ValidationError) as caught:
        services.assign_course(supervisor, course, [employee, outsider, teammate], DUE)

    assert "emp-other" in " ".join(caught.value.messages)
    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
def test_an_inactive_employee_rejects_the_whole_request(
    supervisor, employee, teammate, course
):
    teammate.is_active = False
    teammate.save()

    with pytest.raises(ValidationError):
        services.assign_course(supervisor, course, [employee, teammate], DUE)

    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
def test_only_a_supervisor_can_bulk_assign(employee, course):
    with pytest.raises(PermissionDenied):
        services.assign_course(employee, course, [employee], DUE)

    assert not TrainingAssignment.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("caught_by", ["validation", "database"])
def test_a_conflict_created_meanwhile_rolls_back_everything(
    monkeypatch, supervisor, employee, teammate, course, caught_by
):
    # Another request assigned the course to the teammate after the skip check.
    make_assignment(teammate, course, supervisor)
    monkeypatch.setattr(services, "_active_assignee_ids", lambda *args: set())
    if caught_by == "database":
        # Skip validation's own check so the database constraint is what fires.
        monkeypatch.setattr(
            TrainingAssignment, "validate_constraints", lambda self, exclude=None: None
        )

    with pytest.raises(services.AssignmentConflict):
        services.assign_course(supervisor, course, [employee, teammate], DUE)

    # The employee assigned earlier in the same request was rolled back too.
    assert not TrainingAssignment.objects.filter(employee=employee).exists()
    assert TrainingAssignment.objects.filter(employee=teammate).count() == 1


@pytest.mark.django_db
def test_a_completed_assignment_does_not_block_assigning_again(
    supervisor, employee, course
):
    make_assignment(employee, course, supervisor, completed_at=timezone.now())

    result = services.assign_course(supervisor, course, [employee], DUE)

    assert result.assigned == [employee]
    assert result.skipped == []
    assert TrainingAssignment.objects.filter(employee=employee).count() == 2


@pytest.mark.django_db
def test_when_everyone_is_already_assigned_nothing_is_created(
    supervisor, employee, teammate, course
):
    first = make_assignment(employee, course, supervisor)
    second = make_assignment(teammate, course, supervisor)
    before = list(TrainingAssignment.objects.values())

    result = services.assign_course(supervisor, course, [employee, teammate], DUE)

    assert result.assigned == []
    assert result.skipped == [employee, teammate]
    # Skipped assignments are unchanged, field for field.
    assert list(TrainingAssignment.objects.values()) == before
    assert {first.pk, second.pk} == set(
        TrainingAssignment.objects.values_list("pk", flat=True)
    )


@pytest.mark.django_db
def test_a_repeated_employee_is_assigned_and_counted_once(
    supervisor, employee, teammate, course
):
    result = services.assign_course(
        supervisor, course, [employee, teammate, employee, employee], DUE
    )

    assert result.assigned == [employee, teammate]
    assert result.skipped == []
    assert TrainingAssignment.objects.filter(employee=employee).count() == 1


@pytest.mark.django_db
def test_a_course_from_another_supervisor_can_be_assigned(
    supervisor, other_supervisor, employee
):
    shared_course = make_course(other_supervisor, title="Forklift Safety Refresher")

    result = services.assign_course(supervisor, shared_course, [employee], DUE)

    assert result.assigned == [employee]
    assignment = TrainingAssignment.objects.get(employee=employee)
    assert assignment.course == shared_course
    assert assignment.assigned_by == supervisor
