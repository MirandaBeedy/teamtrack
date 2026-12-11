from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from conftest import make_assignment, make_course
from training.models import TrainingAssignment


@pytest.fixture
def course(supervisor):
    return make_course(supervisor)


def unsaved_duplicate(employee, course, supervisor):
    return TrainingAssignment(
        employee=employee,
        course=course,
        assigned_by=supervisor,
        due_date=timezone.localdate() + timedelta(days=30),
    )


@pytest.mark.django_db
def test_second_active_assignment_of_same_course_is_refused(
    supervisor, employee, course
):
    first = make_assignment(employee, course, supervisor)

    # Validation level: a readable message, not a database error.
    duplicate = unsaved_duplicate(employee, course, supervisor)
    with pytest.raises(ValidationError) as caught:
        duplicate.full_clean()
    assert "already has an active assignment" in " ".join(caught.value.messages)

    # Database level: a raw save that skips validation is still refused.
    with pytest.raises(IntegrityError), transaction.atomic():
        unsaved_duplicate(employee, course, supervisor).save()
    assert TrainingAssignment.objects.filter(employee=employee).count() == 1

    # Once the first is complete, the same course can be assigned again.
    first.completed_at = timezone.now()
    first.full_clean()
    first.save()
    again = unsaved_duplicate(employee, course, supervisor)
    again.full_clean()
    again.save()
    assert TrainingAssignment.objects.filter(employee=employee).count() == 2


@pytest.mark.django_db
def test_different_employees_can_each_have_an_active_assignment(
    supervisor, employee, course
):
    from accounts.models import Profile
    from conftest import make_user

    teammate = make_user("emp-beta", Profile.Role.EMPLOYEE, supervisor=supervisor)
    make_assignment(employee, course, supervisor)

    second = unsaved_duplicate(teammate, course, supervisor)
    second.full_clean()
    second.save()

    assert TrainingAssignment.objects.filter(course=course).count() == 2
    assert TrainingAssignment.objects.filter(completed_at__isnull=True).count() == 2


@pytest.mark.django_db
def test_same_employee_can_have_active_assignments_for_different_courses(
    supervisor, employee, course
):
    other_course = make_course(supervisor, title="Writing Clear Ticket Notes")
    make_assignment(employee, course, supervisor)

    second = unsaved_duplicate(employee, other_course, supervisor)
    second.full_clean()
    second.save()

    assert (
        TrainingAssignment.objects.filter(
            employee=employee, completed_at__isnull=True
        ).count()
        == 2
    )


@pytest.mark.django_db
def test_several_completed_assignments_of_same_course_are_allowed(
    supervisor, employee, course
):
    now = timezone.now()
    make_assignment(employee, course, supervisor, completed_at=now)
    make_assignment(employee, course, supervisor, completed_at=now)

    # A raw save past validation is accepted by the database as well.
    completed = unsaved_duplicate(employee, course, supervisor)
    completed.completed_at = now
    completed.save()

    assert (
        TrainingAssignment.objects.filter(
            employee=employee, course=course, completed_at__isnull=False
        ).count()
        == 3
    )
