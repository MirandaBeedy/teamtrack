import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from conftest import make_course
from training.models import Course, TrainingAssignment

NEW_COURSE = {
    "title": "Active Listening",
    "description": "Fictional course on reflecting and confirming.",
    "external_link": "https://learn.example.com/listening",
    "estimated_minutes": "75",
}


def stored_files(root):
    return sorted(p.name for p in root.rglob("*") if p.is_file())


# --- Shared catalog access -------------------------------------------------


@pytest.mark.django_db
def test_every_valid_user_can_read_the_shared_catalog(
    client, supervisor, other_supervisor, employee
):
    course = make_course(supervisor)
    for user in (supervisor, other_supervisor, employee):
        client.force_login(user)
        listing = client.get(reverse("training:course_list"))
        detail = client.get(reverse("training:course_detail", args=[course.pk]))
        assert listing.status_code == 200
        assert course.title in listing.text
        assert detail.status_code == 200


@pytest.mark.django_db
def test_catalog_requires_sign_in_and_a_profile(client, supervisor):
    from conftest import User

    course = make_course(supervisor)
    for url in (
        reverse("training:course_list"),
        reverse("training:course_detail", args=[course.pk]),
    ):
        assert client.get(url).status_code == 302
    client.force_login(User.objects.create_user("no-profile", password="x-1"))
    assert client.get(reverse("training:course_list")).status_code == 403


@pytest.mark.django_db
def test_edit_and_delete_buttons_show_only_for_the_creator(
    client, supervisor, other_supervisor, employee
):
    course = make_course(supervisor)
    edit_url = reverse("training:course_edit", args=[course.pk])
    delete_url = reverse("training:course_delete", args=[course.pk])
    detail_url = reverse("training:course_detail", args=[course.pk])

    client.force_login(supervisor)
    text = client.get(detail_url).text
    assert edit_url in text and delete_url in text
    for user in (other_supervisor, employee):
        client.force_login(user)
        text = client.get(detail_url).text
        assert edit_url not in text and delete_url not in text


@pytest.mark.django_db
def test_missing_course_returns_404(client, supervisor):
    client.force_login(supervisor)
    for name in ("course_detail", "course_edit", "course_delete"):
        url = reverse(f"training:{name}", args=[999999])
        assert client.get(url).status_code == 404


# --- Create ----------------------------------------------------------------


@pytest.mark.django_db
def test_supervisor_creates_a_course_with_material(
    client, supervisor, protected_media_in_tmp
):
    client.force_login(supervisor)

    response = client.post(
        reverse("training:course_new"),
        {**NEW_COURSE, "material": SimpleUploadedFile("listening.pdf", b"%PDF-1")},
    )

    course = Course.objects.get(title="Active Listening")
    assert response.status_code == 302
    assert response["Location"] == reverse("training:course_detail", args=[course.pk])
    assert course.created_by == supervisor
    assert course.estimated_minutes == 75
    assert course.external_link == "https://learn.example.com/listening"
    assert course.material.name.startswith("course_materials/")
    assert course.material_filename == "listening.pdf"
    assert stored_files(protected_media_in_tmp) == ["listening.pdf"]


@pytest.mark.django_db
def test_material_and_external_link_are_optional(client, supervisor):
    client.force_login(supervisor)

    client.post(reverse("training:course_new"), {**NEW_COURSE, "external_link": ""})

    course = Course.objects.get(title="Active Listening")
    assert not course.material
    assert course.external_link == ""


@pytest.mark.django_db
def test_same_file_name_uploaded_twice_gets_unique_storage_names(
    supervisor, protected_media_in_tmp
):
    first = make_course(
        supervisor, title="One", material=SimpleUploadedFile("guide.txt", b"1")
    )
    second = make_course(
        supervisor, title="Two", material=SimpleUploadedFile("guide.txt", b"2")
    )

    assert first.material.name != second.material.name
    assert first.material_filename == second.material_filename == "guide.txt"
    with first.material.open("rb") as one, second.material.open("rb") as two:
        assert (one.read(), two.read()) == (b"1", b"2")


@pytest.mark.django_db
def test_employee_cannot_create_a_course(client, employee):
    client.force_login(employee)

    assert client.get(reverse("training:course_new")).status_code == 403
    assert client.post(reverse("training:course_new"), NEW_COURSE).status_code == 403
    assert not Course.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["title", "description", "estimated_minutes"])
def test_required_fields(client, supervisor, field):
    client.force_login(supervisor)

    response = client.post(reverse("training:course_new"), {**NEW_COURSE, field: ""})

    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert not Course.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("minutes", ["0", "-5", "abc", "1.5"])
def test_estimated_time_must_be_a_positive_whole_number_of_minutes(
    client, supervisor, minutes
):
    client.force_login(supervisor)

    response = client.post(
        reverse("training:course_new"), {**NEW_COURSE, "estimated_minutes": minutes}
    )

    assert "estimated_minutes" in response.context["form"].errors
    assert not Course.objects.exists()


@pytest.mark.django_db
def test_external_link_must_be_a_web_address(client, supervisor):
    client.force_login(supervisor)

    response = client.post(
        reverse("training:course_new"),
        {**NEW_COURSE, "external_link": "javascript:alert(1)"},
    )

    assert "external_link" in response.context["form"].errors
    assert not Course.objects.exists()


@pytest.mark.django_db
def test_rejected_upload_is_not_stored(client, supervisor, protected_media_in_tmp):
    client.force_login(supervisor)

    response = client.post(
        reverse("training:course_new"),
        {**NEW_COURSE, "material": SimpleUploadedFile("page.html", b"<script>")},
    )

    assert "material" in response.context["form"].errors
    assert not Course.objects.exists()
    assert stored_files(protected_media_in_tmp) == []


@pytest.mark.parametrize(
    ("minutes", "shown"),
    [(5, "5 min"), (60, "1 h"), (90, "1 h 30 min"), (125, "2 h 5 min")],
)
def test_estimated_time_display(minutes, shown):
    assert Course(estimated_minutes=minutes).estimated_time_display == shown


# --- Edit, replace and remove material --------------------------------------


@pytest.mark.django_db
def test_replacing_material_deletes_the_old_file_only_after_commit(
    client, supervisor, protected_media_in_tmp, django_capture_on_commit_callbacks
):
    course = make_course(
        supervisor, material=SimpleUploadedFile("old.txt", b"Old version.")
    )
    client.force_login(supervisor)

    with django_capture_on_commit_callbacks() as callbacks:
        client.post(
            reverse("training:course_edit", args=[course.pk]),
            {**NEW_COURSE, "material": SimpleUploadedFile("new.txt", b"New.")},
        )
        # Before the commit, both files are still on disk.
        assert stored_files(protected_media_in_tmp) == ["new.txt", "old.txt"]
    for callback in callbacks:
        callback()

    course.refresh_from_db()
    assert course.material_filename == "new.txt"
    assert course.title == "Active Listening"
    assert course.created_by == supervisor
    assert stored_files(protected_media_in_tmp) == ["new.txt"]


@pytest.mark.django_db
def test_editing_without_a_new_file_keeps_the_material(
    client, supervisor, protected_media_in_tmp, django_capture_on_commit_callbacks
):
    course = make_course(supervisor, material=SimpleUploadedFile("keep.txt", b"K"))
    name = course.material.name
    client.force_login(supervisor)

    with django_capture_on_commit_callbacks(execute=True):
        client.post(reverse("training:course_edit", args=[course.pk]), NEW_COURSE)

    course.refresh_from_db()
    assert course.material.name == name
    assert stored_files(protected_media_in_tmp) == ["keep.txt"]


@pytest.mark.django_db
def test_removing_material_deletes_the_file_after_commit(
    client, supervisor, protected_media_in_tmp, django_capture_on_commit_callbacks
):
    course = make_course(supervisor, material=SimpleUploadedFile("gone.txt", b"G"))
    client.force_login(supervisor)

    with django_capture_on_commit_callbacks() as callbacks:
        client.post(
            reverse("training:course_edit", args=[course.pk]),
            {**NEW_COURSE, "material-clear": "on"},
        )
        assert stored_files(protected_media_in_tmp) == ["gone.txt"]
    for callback in callbacks:
        callback()

    course.refresh_from_db()
    assert not course.material
    assert stored_files(protected_media_in_tmp) == []


@pytest.mark.django_db
def test_invalid_edit_changes_nothing(client, supervisor, protected_media_in_tmp):
    course = make_course(supervisor, material=SimpleUploadedFile("keep.txt", b"K"))
    client.force_login(supervisor)

    response = client.post(
        reverse("training:course_edit", args=[course.pk]),
        {
            **NEW_COURSE,
            "estimated_minutes": "0",
            "material": SimpleUploadedFile("other.txt", b"O"),
        },
    )

    assert response.status_code == 200
    course.refresh_from_db()
    assert course.title == "Handling Escalations"
    assert course.material_filename == "keep.txt"
    assert stored_files(protected_media_in_tmp) == ["keep.txt"]


@pytest.mark.django_db
def test_failed_save_removes_the_new_upload_and_keeps_the_old_file(
    supervisor, protected_media_in_tmp, monkeypatch
):
    from training import services

    course = make_course(supervisor, material=SimpleUploadedFile("keep.txt", b"K"))
    course.material = SimpleUploadedFile("new.txt", b"N")

    # Simulate the database failing after the file was written to storage.
    original_save = Course.save

    def save_then_fail(self, *args, **kwargs):
        original_save(self, *args, **kwargs)
        raise RuntimeError("database write failed")

    monkeypatch.setattr(Course, "save", save_then_fail)

    with pytest.raises(RuntimeError):
        services.save_course(course)

    assert stored_files(protected_media_in_tmp) == ["keep.txt"]
    monkeypatch.undo()
    assert Course.objects.get(pk=course.pk).material_filename == "keep.txt"


# --- Delete ----------------------------------------------------------------


@pytest.mark.django_db
def test_creator_deletes_a_course_and_its_file_after_commit(
    client, supervisor, protected_media_in_tmp, django_capture_on_commit_callbacks
):
    course = make_course(supervisor, material=SimpleUploadedFile("bye.txt", b"B"))
    client.force_login(supervisor)

    with django_capture_on_commit_callbacks() as callbacks:
        response = client.post(reverse("training:course_delete", args=[course.pk]))
        assert stored_files(protected_media_in_tmp) == ["bye.txt"]
    for callback in callbacks:
        callback()

    assert response["Location"] == reverse("training:course_list")
    assert not Course.objects.filter(pk=course.pk).exists()
    assert stored_files(protected_media_in_tmp) == []


@pytest.mark.django_db
def test_course_with_assignments_cannot_be_deleted(
    client,
    supervisor,
    employee,
    protected_media_in_tmp,
    django_capture_on_commit_callbacks,
):
    course = make_course(supervisor, material=SimpleUploadedFile("kept.txt", b"K"))
    # Created directly; test_assign_view.py covers the Phase 5 assign workflow.
    assignment = TrainingAssignment(
        employee=employee,
        course=course,
        assigned_by=supervisor,
        due_date="2027-01-15",
    )
    assignment.full_clean()
    assignment.save()
    client.force_login(supervisor)

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            reverse("training:course_delete", args=[course.pk]), follow=True
        )

    assert response.status_code == 200
    assert response.redirect_chain[-1][0] == reverse(
        "training:course_detail", args=[course.pk]
    )
    shown = [str(message) for message in response.context["messages"]]
    assert shown == ["This course has training assignments, so it can't be deleted."]
    assert Course.objects.filter(pk=course.pk).exists()
    assert TrainingAssignment.objects.filter(pk=assignment.pk).exists()
    assert stored_files(protected_media_in_tmp) == ["kept.txt"]


# --- Navigation ------------------------------------------------------------


@pytest.mark.django_db
def test_training_link_in_navigation_for_both_roles(client, supervisor, employee):
    for user in (supervisor, employee):
        client.force_login(user)
        text = client.get(reverse("dashboard:home")).text
        assert reverse("training:course_list") in text
