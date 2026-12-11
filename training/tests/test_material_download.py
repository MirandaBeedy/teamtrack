import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from conftest import User, make_course


@pytest.fixture
def course(supervisor):
    return make_course(
        supervisor,
        material=SimpleUploadedFile("escalation-guide.txt", b"Fictional guide."),
    )


@pytest.mark.django_db
def test_material_download_requires_sign_in_and_a_valid_profile(
    client, course, employee
):
    url = reverse("training:course_material", args=[course.pk])

    # Anonymous: sent to sign in, and no file content is returned.
    anonymous = client.get(url)
    assert anonymous.status_code == 302
    assert anonymous["Location"].startswith(reverse(settings.LOGIN_URL))

    # Signed in but no TeamTrack profile (e.g. a command-line superuser): 403.
    no_profile = User.objects.create_user("no-profile", password="x-pass-123")
    client.force_login(no_profile)
    assert client.get(url).status_code == 403

    # A valid user gets the file, always as an attachment (never inline).
    client.force_login(employee)
    response = client.get(url)
    assert response.status_code == 200
    assert response["Content-Disposition"] == (
        'attachment; filename="escalation-guide.txt"'
    )
    # Never cached by shared caches or kept on disk by the browser.
    cache_control = {d.strip() for d in response["Cache-Control"].split(",")}
    assert {"private", "no-store"} <= cache_control
    assert response["X-Content-Type-Options"] == "nosniff"
    assert b"".join(response.streaming_content) == b"Fictional guide."


@pytest.mark.django_db
def test_course_without_material_returns_404(client, supervisor):
    course = make_course(supervisor)
    client.force_login(supervisor)

    response = client.get(reverse("training:course_material", args=[course.pk]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_missing_course_returns_404(client, supervisor):
    client.force_login(supervisor)

    response = client.get(reverse("training:course_material", args=[999999]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_protected_files_have_no_public_url(client, course, supervisor):
    name = course.material.name  # course_materials/<uuid>/escalation-guide.txt
    client.force_login(supervisor)

    # The storage refuses to build a URL for the file.
    with pytest.raises(ValueError, match="not accessible via a URL"):
        _ = course.material.url

    # No public route serves the folder, signed in or not.
    for prefix in ("/protected_media/", "/media/", "/static/", "/"):
        assert client.get(prefix + name).status_code == 404
    client.logout()
    for prefix in ("/protected_media/", "/media/", "/static/", "/"):
        response = client.get(prefix + name)
        assert response.status_code in (302, 404)
        assert b"Fictional guide." not in response.content
