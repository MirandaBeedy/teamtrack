import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from conftest import make_course
from training.models import Course

EDIT_DATA = {
    "title": "Rewritten title",
    "description": "Rewritten description.",
    "external_link": "",
    "estimated_minutes": "90",
}


@pytest.fixture
def course(supervisor):
    return make_course(
        supervisor,
        material=SimpleUploadedFile("guide.txt", b"Original material."),
        external_link="https://learn.example.com/escalations",
    )


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["other_supervisor", "employee"])
@pytest.mark.parametrize("action", ["course_edit", "course_delete"])
def test_only_the_creator_can_edit_or_delete_a_course(
    client,
    course,
    supervisor,
    other_supervisor,
    employee,
    who,
    action,
    protected_media_in_tmp,
):
    intruder = {"other_supervisor": other_supervisor, "employee": employee}[who]
    client.force_login(intruder)
    url = reverse(f"training:{action}", args=[course.pk])
    material_name = course.material.name

    page = client.get(url)
    # A crafted POST, as if the hidden Edit/Delete buttons were still there,
    # also trying to replace the material file.
    post = client.post(
        url,
        {**EDIT_DATA, "material": SimpleUploadedFile("evil.txt", b"Replaced.")},
    )

    assert page.status_code == 403
    assert post.status_code == 403
    course = Course.objects.get(pk=course.pk)  # still exists
    assert course.title == "Handling Escalations"
    assert course.description == "How to take ownership of an escalated case."
    assert course.external_link == "https://learn.example.com/escalations"
    assert course.estimated_minutes == 45
    assert course.created_by_id == supervisor.pk
    assert course.material.name == material_name
    with course.material.open("rb") as stored:
        assert stored.read() == b"Original material."
    # The unauthorized replacement was never written to storage.
    stored_files = [p for p in protected_media_in_tmp.rglob("*") if p.is_file()]
    assert [p.name for p in stored_files] == ["guide.txt"]


@pytest.mark.django_db
def test_creator_can_edit_their_own_course(client, supervisor, course):
    client.force_login(supervisor)

    response = client.post(reverse("training:course_edit", args=[course.pk]), EDIT_DATA)

    assert response.status_code == 302
    course.refresh_from_db()
    assert course.title == "Rewritten title"
    assert course.created_by == supervisor
