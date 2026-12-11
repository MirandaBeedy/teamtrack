"""Fictional coaching records for the ``seed`` command.

Each record is identified by its employee and its discussion notes, which
are unique within the demo data. A record that already exists is left
exactly as it is (no addenda or state changes are added to it). Every
record goes through the coaching services, so each one is fully validated.
Dates are relative to the day the record is first created.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from . import services
from .models import CoachingRecord

User = get_user_model()
T = CoachingRecord.RecordType

# state: "draft", "shared", "acknowledged" or "follow_up_completed".
# Days are offsets from today. All names and text are fictional.
RECORDS = [
    # Morgan Reyes's team
    {
        "author": "mreyes",
        "employee": "jellis",
        "record_type": T.COACHING,
        "days_ago": 1,
        "notes": "Reviewed three recorded calls about billing questions. Jordan "
        "explained charges clearly but rushed the closing summary.",
        "expectations": "Use the closing checklist on every billing call.",
        "state": "draft",
    },
    {
        "author": "mreyes",
        "employee": "jellis",
        "record_type": T.CORRECTIVE,
        "days_ago": 4,
        "notes": "Two tickets last week were closed before the customer "
        "confirmed the fix.",
        "expectations": "Wait for customer confirmation or 48 hours before "
        "closing a ticket.",
        "follow_up_in": 5,
        "state": "shared",
    },
    {
        "author": "mreyes",
        "employee": "cbrooks",
        "record_type": T.POSITIVE,
        "days_ago": 10,
        "notes": "Casey turned around a frustrated customer on the outage call "
        "and documented the workaround for the team.",
        "state": "acknowledged",
        "comment": "Thanks! Happy to walk the team through the workaround.",
    },
    {
        "author": "mreyes",
        "employee": "cbrooks",
        "record_type": T.COACHING,
        "days_ago": 20,
        "notes": "Discussed mentoring newer specialists during peak hours.",
        "expectations": "Shadow one new specialist for an hour each week.",
        "state": "acknowledged",
        "comment": "I'd like help finding time for this during busy weeks.",
        "addenda": [
            "Agreed to block Thursday 2-3 PM for shadowing so queue coverage "
            "isn't affected."
        ],
    },
    {
        "author": "mreyes",
        "employee": "tnguyen",
        "record_type": T.CHECK_IN,
        "days_ago": 9,
        "notes": "Monthly check-in. Knowledge base backlog is down to 14 articles.",
        "expectations": "Draft the five most-viewed outdated articles.",
        "follow_up_in": -2,
        "state": "acknowledged",
        "comment": "",
    },
    {
        "author": "mreyes",
        "employee": "tnguyen",
        "record_type": T.COACHING,
        "days_ago": 30,
        "notes": "Coached on writing article titles customers search for.",
        "follow_up_in": -16,
        "state": "follow_up_completed",
        "comment": "The search-term report was really useful.",
    },
    {
        "author": "mreyes",
        "employee": "bkim",
        "record_type": T.CHECK_IN,
        "days_ago": 7,
        "notes": "First check-in after moving to the chat queue.",
        "follow_up_in": 0,
        "state": "shared",
    },
    # Priya Natarajan's team
    {
        "author": "pnatarajan",
        "employee": "rokafor",
        "record_type": T.COACHING,
        "days_ago": 2,
        "notes": "Notes on route planning for the new warehouse layout.",
        "state": "draft",
    },
    {
        "author": "pnatarajan",
        "employee": "alindqvist",
        "record_type": T.POSITIVE,
        "days_ago": 6,
        "notes": "Avery's cycle-count report caught a receiving error before "
        "month end.",
        "state": "acknowledged",
        "comment": "Thank you.",
    },
    {
        "author": "pnatarajan",
        "employee": "sdelgado",
        "record_type": T.CORRECTIVE,
        "days_ago": 3,
        "notes": "A work order was marked complete without the safety sign-off.",
        "expectations": "Attach the signed safety checklist to every work order.",
        "follow_up_in": 10,
        "state": "shared",
    },
]


def seed_coaching(usable_usernames):
    """Create missing demo records. Returns (created, present, conflicts)."""
    created, present, conflicts = 0, 0, []
    today = timezone.localdate()
    for spec in RECORDS:
        label = f"coaching record for '{spec['employee']}'"
        if not {spec["author"], spec["employee"]} <= usable_usernames:
            conflicts.append(f"{label} was skipped because its account was skipped.")
            continue
        employee = User.objects.get(username=spec["employee"])
        if CoachingRecord.objects.filter(
            employee=employee, notes=spec["notes"]
        ).exists():
            present += 1
            continue
        author = User.objects.get(username=spec["author"])
        conversation_date = today - timedelta(days=spec["days_ago"])
        follow_up_in = spec.get("follow_up_in")
        try:
            with transaction.atomic():
                record = services.create_record(
                    author,
                    employee,
                    share=spec["state"] != "draft",
                    record_type=spec["record_type"],
                    conversation_date=conversation_date,
                    notes=spec["notes"],
                    expectations=spec.get("expectations", ""),
                    follow_up_date=None
                    if follow_up_in is None
                    else conversation_date
                    + timedelta(days=spec["days_ago"] + follow_up_in),
                )
                if spec["state"] in ("acknowledged", "follow_up_completed"):
                    services.acknowledge_record(record, spec.get("comment", ""))
                for text in spec.get("addenda", []):
                    services.add_addendum(record, author, text)
                if spec["state"] == "follow_up_completed":
                    services.complete_follow_up(record, author)
        except ValidationError as error:
            conflicts.append(f"{label} failed validation: {'; '.join(error.messages)}")
            continue
        created += 1
    return created, present, conflicts
