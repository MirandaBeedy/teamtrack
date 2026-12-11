from io import StringIO

import pytest
from django.core.management import call_command

from coaching.models import CoachingAddendum, CoachingRecord


def run_seed():
    out = StringIO()
    call_command("seed", stdout=out, stderr=StringIO())
    return out.getvalue()


@pytest.mark.django_db
def test_seed_adds_coaching_in_every_state():
    out = run_seed()

    records = CoachingRecord.objects.all()
    assert "Coaching records: 10 created" in out
    assert records.filter(status="draft").exists()
    assert records.awaiting_acknowledgment().exists()
    acknowledged = records.filter(acknowledged_at__isnull=False)
    assert acknowledged.exclude(employee_comment="").exists()
    assert records.follow_up_due().exists()
    assert records.filter(follow_up_completed_at__isnull=False).exists()
    # A hand-written addendum as well as the automatic follow-up one.
    assert CoachingAddendum.objects.exclude(text__contains="marked complete").exists()
    assert CoachingAddendum.objects.filter(text__contains="marked complete").exists()
    assert set(records.values_list("record_type", flat=True)) == set(
        CoachingRecord.RecordType.values
    )
    # Both supervisors' teams have records.
    assert records.values("author").distinct().count() == 2
    for record in records:
        record.full_clean()
        assert record.author == record.employee.profile.supervisor


@pytest.mark.django_db
def test_seed_twice_adds_no_coaching_duplicates_and_keeps_edits():
    run_seed()
    counts = (CoachingRecord.objects.count(), CoachingAddendum.objects.count())
    draft = CoachingRecord.objects.filter(status="draft").first()
    CoachingRecord.objects.filter(pk=draft.pk).update(expectations="Edited by hand.")

    out = run_seed()

    assert (CoachingRecord.objects.count(), CoachingAddendum.objects.count()) == counts
    draft.refresh_from_db()
    assert draft.expectations == "Edited by hand."
    assert "Coaching records: 0 created, 10 already present" in out
