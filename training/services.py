"""Training services. Course writes go through here.

Each service runs full model validation before saving. Callers have already
checked access (404 for out of scope, 403 for a forbidden action).

Material files: every upload gets its own unique folder, so a new file never
overwrites another. A replaced or cleared file, and the file of a deleted
course, is removed only after the database change commits, so a failed or
rolled-back change never loses a file a course still points to.
"""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import ProtectedError

from accounts.models import Profile

from .models import Course
from .storage import protected_storage


class CourseInUse(Exception):
    """The course has assignments, so it can't be deleted."""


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

    Raises ``CourseInUse`` when assignments protect the course; the course
    and its file are left exactly as they were.
    """
    material_name = course.material.name
    try:
        with transaction.atomic():
            course.delete()
            _delete_file_after_commit(material_name)
    except ProtectedError as error:
        raise CourseInUse(
            "This course has training assignments, so it can't be deleted."
        ) from error
