import pytest
from django.urls import reverse

from coaching.models import CoachingRecord
from conftest import make_coaching_record

EDIT_DATA = {
    "record_type": CoachingRecord.RecordType.CORRECTIVE,
    "conversation_date": "2026-12-01",
    "notes": "Rewritten notes.",
    "expectations": "",
    "follow_up_date": "",
}


@pytest.mark.django_db
@pytest.mark.parametrize("action", ["edit", "delete"])
def test_acknowledged_record_is_locked_against_edit_and_delete(
    client, supervisor, employee, action
):
    record = make_coaching_record(employee, author=supervisor, acknowledged=True)
    acknowledged_at = record.acknowledged_at
    client.force_login(supervisor)

    # A crafted POST, as if the hidden Edit/Delete buttons were still there.
    response = client.post(reverse(f"coaching:{action}", args=[record.pk]), EDIT_DATA)

    assert response.status_code == 403
    record = CoachingRecord.objects.get(pk=record.pk)  # still exists
    assert record.notes == "Original discussion notes."
    assert record.record_type == CoachingRecord.RecordType.COACHING
    assert record.employee_comment == "I reviewed this."
    assert record.author == supervisor
    assert record.acknowledged_at == acknowledged_at


@pytest.mark.django_db
@pytest.mark.parametrize("action", ["edit", "delete"])
def test_acknowledged_record_edit_and_delete_pages_are_refused(
    client, supervisor, employee, action
):
    record = make_coaching_record(employee, author=supervisor, acknowledged=True)
    client.force_login(supervisor)

    response = client.get(reverse(f"coaching:{action}", args=[record.pk]))

    assert response.status_code == 403


@pytest.mark.django_db
def test_acknowledged_record_detail_offers_no_edit_or_delete(
    client, supervisor, employee
):
    record = make_coaching_record(employee, author=supervisor, acknowledged=True)
    client.force_login(supervisor)

    text = client.get(reverse("coaching:detail", args=[record.pk])).text

    assert reverse("coaching:edit", args=[record.pk]) not in text
    assert reverse("coaching:delete", args=[record.pk]) not in text
