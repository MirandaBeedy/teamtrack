import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from training.forms import CourseForm
from training.models import Course

MB = 1024 * 1024

COURSE_DATA = {
    "title": "Safe Lifting",
    "description": "Fictional warehouse safety refresher.",
    "external_link": "",
    "estimated_minutes": "30",
}


def upload(name, size=16):
    return SimpleUploadedFile(name, b"x" * size)


def form_with(material):
    return CourseForm(COURSE_DATA, {"material": material})


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "page.html",
        "page.htm",
        "drawing.svg",
        "script.js",
        "setup.exe",
        "macro.docm",
        "no-extension",
        "report.pdf.html",
    ],
)
def test_disallowed_material_types_are_rejected(name):
    form = form_with(upload(name))

    assert not form.is_valid()
    assert "material" in form.errors


@pytest.mark.django_db
def test_material_over_10_mb_is_rejected():
    form = form_with(upload("big.pdf", size=10 * MB + 1))

    assert not form.is_valid()
    assert "10 MB" in form.errors["material"][0]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "guide.pdf",
        "guide.doc",
        "guide.docx",
        "slides.ppt",
        "slides.pptx",
        "sheet.xls",
        "sheet.xlsx",
        "notes.txt",
        "diagram.png",
        "photo.jpg",
        "photo.jpeg",
        "UPPER.PDF",
    ],
)
def test_allowed_material_types_up_to_10_mb_are_accepted(name):
    assert form_with(upload(name)).is_valid()


@pytest.mark.django_db
def test_material_of_exactly_10_mb_is_accepted():
    assert form_with(upload("big.pdf", size=10 * MB)).is_valid()


@pytest.mark.django_db
def test_model_validation_enforces_the_rules_outside_forms(supervisor):
    # Services and the seed command call full_clean(), not the form.
    course = Course(
        created_by=supervisor,
        title="Bypass attempt",
        description="Not a form.",
        estimated_minutes=10,
        material=upload("page.svg"),
    )

    with pytest.raises(ValidationError) as error:
        course.full_clean()

    assert "material" in error.value.message_dict
