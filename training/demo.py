"""Fictional training courses for the ``seed`` command.

Each course is identified by its title. A course that already exists is
left exactly as it is (including its material file). Every course goes
through ``services.save_course``, so it is fully validated, upload rules
included, and its material is written to private storage.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile

from . import services
from .models import Course

User = get_user_model()


def _tiny_pdf(text):
    """A minimal one-page PDF showing ``text``. Fictional demo content only."""
    stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return pdf


# All titles, text, links (example.com) and files are fictional.
COURSES = [
    # Morgan Reyes
    {
        "creator": "mreyes",
        "title": "De-escalation Basics",
        "description": "Recognize rising frustration on a call, acknowledge "
        "it, and steer the conversation back to a solution.",
        "external_link": "https://learn.example.com/de-escalation",
        "estimated_minutes": 45,
        "material": (
            "de-escalation-checklist.txt",
            b"De-escalation checklist (fictional demo material)\n"
            b"1. Let the customer finish.\n"
            b"2. Name the problem back to them.\n"
            b"3. Say what you will do next and when.\n",
        ),
    },
    {
        "creator": "mreyes",
        "title": "Writing Clear Ticket Notes",
        "description": "Write ticket notes the next specialist can act on "
        "without calling the customer again.",
        "estimated_minutes": 30,
        "material": (
            "ticket-notes-guide.pdf",
            _tiny_pdf("Writing Clear Ticket Notes - fictional demo guide"),
        ),
    },
    {
        "creator": "mreyes",
        "title": "Knowledge Base Style Guide",
        "description": "House style for knowledge base articles: titles "
        "customers search for, short steps and screenshots.",
        "external_link": "https://learn.example.com/kb-style",
        "estimated_minutes": 60,
    },
    # Priya Natarajan
    {
        "creator": "pnatarajan",
        "title": "Forklift Safety Refresher",
        "description": "Annual refresher on pre-shift inspections, load "
        "limits and pedestrian zones.",
        "estimated_minutes": 90,
        "material": (
            "forklift-safety-refresher.pdf",
            _tiny_pdf("Forklift Safety Refresher - fictional demo handout"),
        ),
    },
    {
        "creator": "pnatarajan",
        "title": "Cycle Counting Fundamentals",
        "description": "How to plan and record cycle counts and investigate "
        "variances before month end.",
        "external_link": "https://learn.example.com/cycle-counting",
        "estimated_minutes": 40,
    },
    {
        "creator": "pnatarajan",
        "title": "Work Order Documentation",
        "description": "Completing a work order: parts used, time spent and "
        "the signed safety checklist.",
        "estimated_minutes": 25,
    },
]


def seed_courses(usable_usernames):
    """Create missing demo courses. Returns (created, present, conflicts)."""
    created, present, conflicts = 0, 0, []
    for spec in COURSES:
        label = f"course '{spec['title']}'"
        if Course.objects.filter(title=spec["title"]).exists():
            present += 1
            continue
        if spec["creator"] not in usable_usernames:
            conflicts.append(f"{label} was skipped because its creator was skipped.")
            continue
        course = Course(
            title=spec["title"],
            description=spec["description"],
            external_link=spec.get("external_link", ""),
            estimated_minutes=spec["estimated_minutes"],
        )
        if "material" in spec:
            filename, content = spec["material"]
            course.material = ContentFile(content, name=filename)
        try:
            services.save_course(
                course, creator=User.objects.get(username=spec["creator"])
            )
        except ValidationError as error:
            conflicts.append(f"{label} failed validation: {'; '.join(error.messages)}")
            continue
        created += 1
    return created, present, conflicts
