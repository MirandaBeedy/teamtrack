"""Fictional uptraining sessions for the ``seed`` command.

Each session is identified by its owning supervisor and title. A session
that already exists is left exactly as it is: its attendees, attendance and
status never change. New sessions go through the scheduling services
(create, record attendance, cancel), so each one is fully validated and
overlap-checked. Past sessions use the services' seed-only ``allow_past``.
Dates are relative to the day the session is first created; times are
Central.
"""

from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from training.models import Course

from . import services
from .models import TrainingSession

User = get_user_model()

ATTENDED, ABSENT, EXCUSED, PENDING = "attended", "absent", "excused", "pending"

# day: days from today. start/end: (hour, minute) in Central time.
# attendees: username -> attendance (recorded only on past sessions).
# cancelled: cancelled after it's created (future sessions only).
SESSIONS = [
    # Morgan Reyes's team
    {
        "supervisor": "mreyes",
        "title": "Call wrap-up refresher",
        "day": -6,
        "start": (9, 0),
        "end": (10, 0),
        "location": "Support room A",
        "course": "Writing Clear Ticket Notes",
        "attendees": {"jellis": ATTENDED},
    },
    {
        "supervisor": "mreyes",
        "title": "Escalation handling workshop",
        "day": -3,
        "start": (13, 0),
        "end": (14, 30),
        "location": "Training room 2",
        "course": "De-escalation Basics",
        "notes": "Role-play three escalated calls. Bring a recent example.",
        # Mixed attendance, one still Pending: needs attendance.
        "attendees": {
            "jellis": ATTENDED,
            "cbrooks": ABSENT,
            "tnguyen": EXCUSED,
            "bkim": PENDING,
        },
    },
    {
        "supervisor": "mreyes",
        "title": "Knowledge base style review",
        "day": -1,
        "start": (10, 0),
        "end": (11, 0),
        "location": "https://meet.example.com/tt-kb-style",
        "course": "Knowledge Base Style Guide",
        "attendees": {"tnguyen": PENDING},
    },
    # A busy day: three sessions, the first two back to back.
    {
        "supervisor": "mreyes",
        "title": "Ticket triage drill",
        "day": 2,
        "start": (9, 0),
        "end": (10, 0),
        "location": "Support room A",
        "attendees": {"jellis": PENDING, "cbrooks": PENDING},
    },
    {
        "supervisor": "mreyes",
        "title": "Quality call review",
        "day": 2,
        "start": (10, 0),
        "end": (11, 0),
        "location": "Support room A",
        "attendees": {"dcarter": PENDING},
    },
    {
        "supervisor": "mreyes",
        "title": "New tools walkthrough",
        "day": 2,
        "start": (13, 0),
        "end": (14, 0),
        "location": "https://meet.example.com/tt-new-tools",
        "notes": "Short demo of the updated ticket queue screens.",
        "attendees": {"bkim": PENDING, "fmorales": PENDING, "hsato": PENDING},
    },
    {
        "supervisor": "mreyes",
        "title": "Reporting queries coaching",
        "day": 5,
        "start": (10, 0),
        "end": (11, 0),
        "location": "Morgan's office",
        "attendees": {"cbrooks": PENDING},
        "cancelled": True,
    },
    {
        "supervisor": "mreyes",
        "title": "Remote headset setup",
        "day": 8,
        "start": (15, 0),
        "end": (15, 30),
        "location": "https://meet.example.com/tt-headsets",
        "attendees": {"iwhitfield": PENDING},
    },
    # Priya Natarajan's team
    {
        "supervisor": "pnatarajan",
        "title": "Dock safety walkthrough",
        "day": -4,
        "start": (8, 0),
        "end": (9, 0),
        "location": "Loading dock 3",
        "course": "Forklift Safety Refresher",
        "attendees": {
            "rokafor": ATTENDED,
            "alindqvist": ATTENDED,
            "sdelgado": ABSENT,
        },
    },
    {
        "supervisor": "pnatarajan",
        "title": "Maintenance log review",
        "day": 1,
        "start": (14, 0),
        "end": (14, 30),
        "location": "https://meet.example.com/tt-maintenance",
        "course": "Work Order Documentation",
        "attendees": {"sdelgado": PENDING},
    },
    {
        "supervisor": "pnatarajan",
        "title": "Cycle count practice",
        "day": 3,
        "start": (9, 0),
        "end": (10, 0),
        "location": "Warehouse aisle 7",
        "course": "Cycle Counting Fundamentals",
        "attendees": {"alindqvist": PENDING},
    },
    {
        "supervisor": "pnatarajan",
        "title": "Forklift refresher practical",
        "day": 6,
        "start": (13, 0),
        "end": (15, 0),
        "location": "Loading dock 3",
        "course": "Forklift Safety Refresher",
        "attendees": {"rokafor": PENDING, "sdelgado": PENDING},
        "cancelled": True,
    },
]


def _local(day, hour_minute):
    return datetime.combine(
        day, time(*hour_minute), tzinfo=timezone.get_current_timezone()
    )


def _create(spec, supervisor, today):
    day = today + timedelta(days=spec["day"])
    course = None
    if spec.get("course"):
        course = Course.objects.filter(title=spec["course"]).first()
    attendees = [User.objects.get(username=username) for username in spec["attendees"]]
    session = services.create_session(
        supervisor,
        title=spec["title"],
        start=_local(day, spec["start"]),
        end=_local(day, spec["end"]),
        location=spec["location"],
        notes=spec.get("notes", ""),
        course=course,
        attendees=attendees,
        allow_past=spec["day"] < 0,
    )
    if spec["day"] < 0:
        statuses = {
            attendee.pk: spec["attendees"][attendee.employee.username]
            for attendee in session.attendees.select_related("employee")
        }
        services.record_attendance(session, supervisor, statuses)
    if spec.get("cancelled"):
        services.cancel_session(session, supervisor)


def seed_sessions(usable_usernames):
    """Create missing demo sessions. Returns (created, present, conflicts)."""
    created, present, conflicts = 0, 0, []
    today = timezone.localdate()
    for spec in SESSIONS:
        label = f"session '{spec['title']}' for '{spec['supervisor']}'"
        people = [spec["supervisor"], *spec["attendees"]]
        missing = [username for username in people if username not in usable_usernames]
        if missing:
            conflicts.append(
                f"{label} was skipped because these accounts were skipped: "
                f"{', '.join(missing)}."
            )
            continue
        supervisor = User.objects.get(username=spec["supervisor"])
        if TrainingSession.objects.filter(
            supervisor=supervisor, title=spec["title"]
        ).exists():
            present += 1
            continue
        try:
            with transaction.atomic():
                _create(spec, supervisor, today)
        except (ValidationError, PermissionDenied) as error:
            detail = (
                "; ".join(error.messages)
                if isinstance(error, ValidationError)
                else str(error)
            )
            conflicts.append(f"{label} failed validation: {detail}")
            continue
        created += 1
    return created, present, conflicts
