from io import StringIO

import pytest
from django.core.management import call_command

from training.models import Course


def run_seed():
    out, err = StringIO(), StringIO()
    call_command("seed", stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def stored_files(root):
    return sorted(p.name for p in root.rglob("*") if p.is_file())


@pytest.mark.django_db
def test_seed_adds_courses_from_both_supervisors(protected_media_in_tmp):
    out, err = run_seed()

    courses = Course.objects.all()
    assert "Training courses: 6 created" in out
    assert "Training courses" not in err
    assert set(courses.values_list("created_by__username", flat=True)) == {
        "mreyes",
        "pnatarajan",
    }
    assert courses.exclude(external_link="").exists()
    assert courses.filter(external_link="").exists()
    with_material = courses.exclude(material="")
    assert with_material.count() == 3
    assert courses.filter(material="").exists()
    for course in courses:
        course.full_clean()
        assert course.created_by.profile.role == "supervisor"
    for course in with_material:
        with course.material.open("rb") as stored:
            assert stored.read()
    # The PDFs are real (if tiny) PDF files.
    pdf = courses.get(title="Forklift Safety Refresher")
    with pdf.material.open("rb") as stored:
        content = stored.read()
    assert content.startswith(b"%PDF-1.4") and content.rstrip().endswith(b"%%EOF")
    assert stored_files(protected_media_in_tmp) == sorted(
        c.material_filename for c in with_material
    )


@pytest.mark.django_db
def test_seed_twice_adds_no_course_duplicates_and_keeps_edits(
    protected_media_in_tmp,
):
    run_seed()
    files = stored_files(protected_media_in_tmp)
    Course.objects.filter(title="De-escalation Basics").update(
        description="Edited by hand.", estimated_minutes=50
    )

    out, _ = run_seed()

    assert "Training courses: 0 created, 6 already present" in out
    assert Course.objects.count() == 6
    edited = Course.objects.get(title="De-escalation Basics")
    assert (edited.description, edited.estimated_minutes) == ("Edited by hand.", 50)
    assert stored_files(protected_media_in_tmp) == files


@pytest.mark.django_db
def test_seed_adds_assignments_in_every_state(protected_media_in_tmp):
    from django.utils import timezone

    from training.models import TrainingAssignment

    out, err = run_seed()

    assignments = TrainingAssignment.objects.all()
    assert "Training assignments: 13 created" in out
    assert "Training assignments" not in err
    assert assignments.open().filter(due_date__gte=timezone.localdate()).exists()
    assert assignments.overdue().exists()
    assert assignments.completed().exclude(completion_note="").exists()
    # Reopened: open again, with the earlier completion cleared. One reopened
    # assignment is past due, so it shows as overdue.
    reopened = assignments.filter(
        employee__username__in=["cbrooks", "alindqvist"],
        course__title__in=["Knowledge Base Style Guide", "Forklift Safety Refresher"],
    )
    assert reopened.count() == 2
    for assignment in reopened:
        assert assignment.completed_at is None
        assert assignment.completion_note == ""
    assert reopened.overdue().count() == 1
    for assignment in assignments:
        assignment.full_clean()
        assert assignment.assigned_by == assignment.employee.profile.supervisor
    # Both teams have assignments.
    assert assignments.values("assigned_by").distinct().count() == 2


@pytest.mark.django_db
def test_seed_twice_adds_no_assignment_duplicates_and_keeps_changes(
    protected_media_in_tmp,
):
    from training.models import TrainingAssignment

    run_seed()
    before = TrainingAssignment.objects.count()
    changed = TrainingAssignment.objects.completed().first()
    TrainingAssignment.objects.filter(pk=changed.pk).update(completion_note="Edited.")

    out, _ = run_seed()

    assert TrainingAssignment.objects.count() == before
    assert "Training assignments: 0 created, 13 already present" in out
    changed.refresh_from_db()
    assert changed.completion_note == "Edited."
