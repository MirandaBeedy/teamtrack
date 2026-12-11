"""Upload rules for course materials. The limits are defined only here.

Only common document and image types are allowed. HTML, SVG and anything
else that a browser might run are refused, and downloads are always sent as
attachments as a second line of defense.
"""

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.template.defaultfilters import filesizeformat

ALLOWED_MATERIAL_EXTENSIONS = [
    "pdf",
    "doc",
    "docx",
    "ppt",
    "pptx",
    "xls",
    "xlsx",
    "txt",
    "png",
    "jpg",
    "jpeg",
]

MAX_MATERIAL_SIZE = 10 * 1024 * 1024  # 10 MB

validate_material_extension = FileExtensionValidator(
    allowed_extensions=ALLOWED_MATERIAL_EXTENSIONS,
    message=(
        "“%(extension)s” files aren't allowed. Upload a PDF, Word, PowerPoint, "
        "Excel, plain text, PNG or JPEG file."
    ),
)


def validate_material_size(file):
    if file.size > MAX_MATERIAL_SIZE:
        raise ValidationError(
            "This file is %(size)s. Course materials can be at most 10 MB.",
            code="file_too_large",
            params={"size": filesizeformat(file.size)},
        )
