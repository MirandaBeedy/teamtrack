"""Coaching services. Every state change goes through here.

Each service runs full model validation before saving. Callers have already
checked scope (404) and role (403); these services enforce the record's state
rules and raise ``CoachingActionRefused`` (a 403) when a change isn't allowed
in the record's current state.
"""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from .models import CoachingAddendum, CoachingRecord

EDITABLE_FIELDS = (
    "record_type",
    "conversation_date",
    "notes",
    "expectations",
    "follow_up_date",
)


class CoachingActionRefused(PermissionDenied):
    """The record's state doesn't allow this action (shown as a 403)."""


def create_record(author, employee, *, share=False, **fields):
    """Create a record written by ``author``, as a draft unless ``share``."""
    record = CoachingRecord(
        author=author,
        employee=employee,
        status=CoachingRecord.Status.SHARED if share else CoachingRecord.Status.DRAFT,
        **{name: fields[name] for name in EDITABLE_FIELDS if name in fields},
    )
    record.full_clean()
    record.save()
    return record


def refuse_if_acknowledged(record):
    """Acknowledged records are locked: their content can't change."""
    if record.is_acknowledged:
        raise CoachingActionRefused(
            "This record was acknowledged and is locked. Add an addendum instead."
        )


def update_record(record, **fields):
    """Change the content of an unacknowledged record. The author never changes.

    The record is re-read inside the transaction (IMMEDIATE mode holds the
    write lock from BEGIN), so an acknowledgment that lands first is seen.
    """
    with transaction.atomic():
        record = CoachingRecord.objects.get(pk=record.pk)
        refuse_if_acknowledged(record)
        for name in EDITABLE_FIELDS:
            if name in fields:
                setattr(record, name, fields[name])
        record.full_clean()
        record.save()
    return record


def delete_record(record):
    """Delete an unacknowledged record. Acknowledged history can't be erased."""
    with transaction.atomic():
        record = CoachingRecord.objects.get(pk=record.pk)
        refuse_if_acknowledged(record)
        record.delete()


def share_record(record):
    """Share a draft so the employee can see and acknowledge it."""
    with transaction.atomic():
        record = CoachingRecord.objects.get(pk=record.pk)
        if not record.is_draft:
            raise CoachingActionRefused("This record is already shared.")
        record.status = CoachingRecord.Status.SHARED
        record.full_clean()
        record.save(update_fields=["status", "updated_at"])
    return record


def refuse_unless_awaiting_acknowledgment(record):
    if record.is_acknowledged:
        raise CoachingActionRefused(
            "You already acknowledged this record. Your comment is locked."
        )
    if not record.awaits_acknowledgment:
        raise CoachingActionRefused("This record isn't ready to acknowledge.")


def acknowledge_record(record, comment=""):
    """The employee confirms receipt and review, with an optional comment.

    Allowed once, on a shared record. The record is re-read inside the
    transaction, so a double submit or a second tab can't overwrite the
    first acknowledgment or its comment.
    """
    with transaction.atomic():
        record = CoachingRecord.objects.get(pk=record.pk)
        refuse_unless_awaiting_acknowledgment(record)
        record.acknowledged_at = timezone.now()
        record.employee_comment = comment.strip()
        record.full_clean()
        record.save(update_fields=["acknowledged_at", "employee_comment", "updated_at"])
    return record


def add_addendum(record, author, text):
    """Add a dated, attributed addendum to an acknowledged record.

    Addenda are how an acknowledged record is corrected or extended: the
    original content stays untouched. Addenda are never edited or deleted.
    """
    with transaction.atomic():
        record = CoachingRecord.objects.get(pk=record.pk)
        if not record.is_acknowledged:
            raise CoachingActionRefused(
                "Addenda are for acknowledged records. Edit the record instead."
            )
        addendum = CoachingAddendum(record=record, author=author, text=text.strip())
        addendum.full_clean()
        addendum.save()
    return addendum


def complete_follow_up(record, supervisor):
    """Mark a shared record's follow-up complete and document it.

    Records when and by whom, and adds an automatic addendum. This is the
    only change allowed on an acknowledged record; the locked content and
    the employee's comment are not touched.
    """
    with transaction.atomic():
        record = CoachingRecord.objects.get(pk=record.pk)
        if record.is_draft:
            raise CoachingActionRefused("Share the record before completing it.")
        if record.follow_up_date is None:
            raise CoachingActionRefused("This record has no follow-up date.")
        if record.follow_up_completed_at is not None:
            raise CoachingActionRefused("This follow-up is already complete.")
        now = timezone.now()
        record.follow_up_completed_at = now
        record.follow_up_completed_by = supervisor
        record.full_clean()
        record.save(
            update_fields=[
                "follow_up_completed_at",
                "follow_up_completed_by",
                "updated_at",
            ]
        )
        name = supervisor.get_full_name() or supervisor.username
        local = timezone.localtime(now)
        addendum = CoachingAddendum(
            record=record,
            author=supervisor,
            text=(
                f"Follow-up (due {record.follow_up_date:%B} "
                f"{record.follow_up_date.day}, {record.follow_up_date.year}) "
                f"marked complete by {name} on {local:%B} {local.day}, "
                f"{local.year}."
            ),
        )
        addendum.full_clean()
        addendum.save()
    return record
