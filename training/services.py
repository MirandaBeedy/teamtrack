"""Training services. Course writes go through here.

Each service runs full model validation before saving. Callers have already
checked access (404 for out of scope, 403 for a forbidden action).

Material files: every upload gets its own unique folder, so a new file never
overwrites another. A replaced or cleared file, and the file of a deleted
course, is removed only after the database change commits, so a failed or
rolled-back change never loses a file a course still points to.
"""

from dataclasses import dataclass, field

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from accounts.models import Profile
from accounts.scoping import visible_employees

from .models import DUPLICATE_ACTIVE_ASSIGNMENT, Course, TrainingAssignment
from .storage import protected_storage


class CourseInUse(Exception):
    """Assignments or linked sessions protect the course from deletion."""


def refuse_unless_creator(course, user):
    """Only a supervisor who created the course may change or delete it (403).

    The role is checked as well as ownership, so a creator account that is
    no longer a supervisor can't change the catalog either.
    """
    profile = getattr(user, "profile", None)
    if (
        profile is None
        or profile.role != Profile.Role.SUPERVISOR
        or course.created_by_id != user.pk
    ):
        raise PermissionDenied(
            "Only the supervisor who created this course can change it."
        )


def _delete_file_after_commit(name):
    if name:
        transaction.on_commit(lambda: protected_storage.delete(name))


def save_course(course, *, creator=None):
    """Validate and save a new or edited course.

    ``course`` already holds the new values (for example from a bound
    ModelForm). A new course needs ``creator``; an existing course keeps the
    creator it has. A replaced or cleared material file is deleted after the
    commit. If saving fails, a newly stored upload is removed again.
    """
    is_new = course.pk is None
    if is_new:
        course.created_by = creator
    course.full_clean()
    old_name = ""
    try:
        with transaction.atomic():
            if not is_new:
                old_name = (
                    Course.objects.filter(pk=course.pk)
                    .values_list("material", flat=True)
                    .get()
                )
            # Saving writes a new upload to storage (under a unique name).
            course.save()
            if old_name and old_name != course.material.name:
                _delete_file_after_commit(old_name)
    except Exception:
        new_name = course.material.name
        if new_name and new_name != old_name:
            protected_storage.delete(new_name)
        raise
    return course


def delete_course(course):
    """Delete a course and then its material file.

    Raises ``CourseInUse`` when assignments or linked sessions protect the
    course; the course and its file are left exactly as they were.
    """
    material_name = course.material.name
    try:
        with transaction.atomic():
            course.delete()
            _delete_file_after_commit(material_name)
    except ProtectedError as error:
        if course.assignments.exists():
            message = "This course has training assignments, so it can't be deleted."
        else:
            message = (
                "This course is linked to uptraining sessions, so it can't be deleted."
            )
        raise CourseInUse(message) from error


@dataclass
class AssignmentResult:
    """Who received the course, and who was skipped (already active).

    Both lists keep the order the employees were submitted in.
    """

    assigned: list = field(default_factory=list)
    skipped: list = field(default_factory=list)


class AssignmentConflict(Exception):
    """An active assignment appeared while this change was being saved."""


def is_duplicate_active_assignment(error):
    """True when a ValidationError is the duplicate-active-assignment rule."""
    if hasattr(error, "error_dict"):
        items = [item for errors in error.error_dict.values() for item in errors]
    else:
        items = error.error_list
    return any(item.code == DUPLICATE_ACTIVE_ASSIGNMENT for item in items)


def _is_duplicate_integrity_error(error):
    """True when the database refused a second active assignment.

    The unique constraint is the only unique rule on assignments besides
    the primary key, so SQLite's "UNIQUE constraint failed" naming both
    columns identifies it. Any other database error is not a conflict.
    """
    text = str(error)
    return (
        "UNIQUE constraint failed" in text
        and "training_trainingassignment.employee_id" in text
        and "training_trainingassignment.course_id" in text
    )


def _display_name(user):
    return user.get_full_name() or user.username


def _active_assignee_ids(course, employee_ids):
    """Which of these employees already have an active assignment of ``course``."""
    return set(
        TrainingAssignment.objects.filter(
            course=course, employee_id__in=employee_ids, completed_at__isnull=True
        ).values_list("employee_id", flat=True)
    )


def assign_course(supervisor, course, employees, due_date):
    """Assign ``course`` to several of the supervisor's employees at once.

    All or nothing: every employee must be one of the supervisor's current,
    active employees, or a ValidationError naming them is raised and nothing
    is created. Employees who already have an active assignment of the
    course are skipped and reported. A repeated employee counts once.

    Runs in one transaction. If a conflicting assignment is created by
    another request in the meantime, everything is rolled back and
    ``AssignmentConflict`` is raised with a readable message.
    """
    profile = getattr(supervisor, "profile", None)
    if profile is None or profile.role != Profile.Role.SUPERVISOR:
        raise PermissionDenied("Only supervisors can assign training.")

    # De-duplicate while keeping the submitted order.
    unique = list({employee.pk: employee for employee in employees}.values())
    if not unique:
        raise ValidationError({"employees": "Choose at least one employee."})

    with transaction.atomic():
        eligible_ids = set(
            visible_employees(supervisor)
            .filter(is_active=True, pk__in=[employee.pk for employee in unique])
            .values_list("pk", flat=True)
        )
        ineligible = [
            employee for employee in unique if employee.pk not in eligible_ids
        ]
        if ineligible:
            names = ", ".join(_display_name(employee) for employee in ineligible)
            raise ValidationError(
                {
                    "employees": (
                        f"Not an active member of your team: {names}. "
                        "Nothing was assigned."
                    )
                }
            )

        already_active = _active_assignee_ids(course, eligible_ids)
        result = AssignmentResult()
        try:
            for employee in unique:
                if employee.pk in already_active:
                    result.skipped.append(employee)
                    continue
                assignment = TrainingAssignment(
                    employee=employee,
                    course=course,
                    assigned_by=supervisor,
                    due_date=due_date,
                )
                assignment.full_clean()
                assignment.save()
                result.assigned.append(employee)
        except ValidationError as error:
            if not is_duplicate_active_assignment(error):
                raise
            raise AssignmentConflict(_CONFLICT_MESSAGE) from error
        except IntegrityError as error:
            if not _is_duplicate_integrity_error(error):
                raise
            raise AssignmentConflict(_CONFLICT_MESSAGE) from error
    return result


_CONFLICT_MESSAGE = (
    "Someone else assigned this course to one of these employees at the same "
    "time, so nothing was assigned. Please try again."
)


class AssignmentActionRefused(PermissionDenied):
    """The assignment's state doesn't allow this action (shown as a 403)."""


def reopen_assignment(assignment):
    """Reopen a completed assignment so the training is done again.

    Clears the completion time and note. The employee, course, due date,
    assigned-by and created time are kept. The row is re-read inside the
    transaction, so a second reopen sees the first.

    Raises ``AssignmentConflict`` (nothing changes) when the employee
    already has an active assignment of the same course. Any other
    validation or database error is raised unchanged.
    """
    try:
        with transaction.atomic():
            assignment = TrainingAssignment.objects.get(pk=assignment.pk)
            if assignment.completed_at is None:
                raise AssignmentActionRefused("This assignment is already open.")
            assignment.completed_at = None
            assignment.completion_note = ""
            assignment.full_clean()
            assignment.save(update_fields=["completed_at", "completion_note"])
    except ValidationError as error:
        if not is_duplicate_active_assignment(error):
            raise
        raise AssignmentConflict(_REOPEN_CONFLICT_MESSAGE) from error
    except IntegrityError as error:
        if not _is_duplicate_integrity_error(error):
            raise
        raise AssignmentConflict(_REOPEN_CONFLICT_MESSAGE) from error
    return assignment


_REOPEN_CONFLICT_MESSAGE = (
    "This employee already has an active assignment for this course, so this "
    "one can't be reopened. Nothing was changed."
)


def complete_assignment(assignment, employee, note=""):
    """The assigned employee marks their assignment complete.

    Only the assignee may complete it; supervisors can't complete training
    on an employee's behalf (403). Allowed once: the row is re-read inside
    the transaction, so a double submit or a second tab can't overwrite the
    original completion time or note.
    """
    with transaction.atomic():
        assignment = TrainingAssignment.objects.get(pk=assignment.pk)
        if assignment.employee_id != employee.pk:
            raise AssignmentActionRefused(
                "Only the assigned employee can complete this training."
            )
        if assignment.completed_at is not None:
            raise AssignmentActionRefused("This assignment is already complete.")
        assignment.completed_at = timezone.now()
        assignment.completion_note = note.strip()
        assignment.full_clean()
        assignment.save(update_fields=["completed_at", "completion_note"])
    return assignment
