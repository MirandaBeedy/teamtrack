"""Records follow the employee: access goes through the current supervisor."""

import pytest
from django.urls import reverse

from accounts.tests.test_scoping import transfer
from coaching.models import CoachingRecord
from conftest import make_coaching_record

EDIT = {
    "record_type": CoachingRecord.RecordType.COACHING,
    "conversation_date": "2026-12-01",
    "notes": "Edited by the new supervisor.",
    "expectations": "",
    "follow_up_date": "",
}


@pytest.fixture
def records(supervisor, employee):
    """Records sup-alpha wrote before emp-alpha moved to sup-beta."""
    return {
        "draft": make_coaching_record(employee, author=supervisor),
        "shared": make_coaching_record(
            employee, author=supervisor, status=CoachingRecord.Status.SHARED
        ),
        "acknowledged": make_coaching_record(
            employee, author=supervisor, acknowledged=True
        ),
    }


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["draft", "shared"])
def test_new_supervisor_edits_transferred_records_and_author_stays(
    client, supervisor, other_supervisor, employee, records, name
):
    transfer(employee, other_supervisor)
    record = records[name]
    client.force_login(other_supervisor)

    response = client.post(reverse("coaching:edit", args=[record.pk]), EDIT)

    assert response.status_code == 302
    record.refresh_from_db()
    assert record.notes == "Edited by the new supervisor."
    assert record.author == supervisor


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["draft", "shared"])
def test_new_supervisor_deletes_transferred_unacknowledged_records(
    client, other_supervisor, employee, records, name
):
    transfer(employee, other_supervisor)
    client.force_login(other_supervisor)

    response = client.post(reverse("coaching:delete", args=[records[name].pk]))

    assert response.status_code == 302
    assert not CoachingRecord.objects.filter(pk=records[name].pk).exists()


@pytest.mark.django_db
def test_new_supervisor_cannot_edit_transferred_acknowledged_record(
    client, other_supervisor, employee, records
):
    transfer(employee, other_supervisor)
    client.force_login(other_supervisor)

    response = client.post(
        reverse("coaching:edit", args=[records["acknowledged"].pk]), EDIT
    )

    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["draft", "shared", "acknowledged"])
def test_previous_supervisor_loses_access_after_transfer(
    client, supervisor, other_supervisor, employee, records, name
):
    transfer(employee, other_supervisor)
    client.force_login(supervisor)
    pk = records[name].pk

    assert client.get(reverse("coaching:detail", args=[pk])).status_code == 404
    assert client.post(reverse("coaching:edit", args=[pk]), EDIT).status_code == 404
    assert client.post(reverse("coaching:delete", args=[pk])).status_code == 404
    listed = client.get(reverse("coaching:list")).context["records"]
    assert records[name] not in listed


@pytest.mark.django_db
def test_transfer_never_changes_the_author(supervisor, other_supervisor, employee):
    record = make_coaching_record(employee, author=supervisor)

    transfer(employee, other_supervisor)

    record.refresh_from_db()
    assert record.author == supervisor
