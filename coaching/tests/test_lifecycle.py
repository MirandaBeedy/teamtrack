"""The supervisor's side of the lifecycle: create, edit, share and delete."""

import pytest
from django.urls import reverse

from accounts.models import Profile
from coaching.models import CoachingRecord
from conftest import make_coaching_record, make_user


def form_data(employee=None, **overrides):
    data = {
        "record_type": CoachingRecord.RecordType.POSITIVE,
        "conversation_date": "2026-12-01",
        "notes": "Great handling of the escalation.",
        "expectations": "",
        "follow_up_date": "",
    }
    if employee is not None:
        data["employee"] = employee.pk
    data.update(overrides)
    return data


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("action", "status"),
    [("draft", CoachingRecord.Status.DRAFT), ("share", CoachingRecord.Status.SHARED)],
)
def test_supervisor_creates_a_draft_or_shared_record(
    client, supervisor, employee, action, status
):
    client.force_login(supervisor)

    response = client.post(reverse("coaching:new"), form_data(employee, action=action))

    record = CoachingRecord.objects.get()
    assert response.status_code == 302
    assert record.status == status
    assert record.author == supervisor
    assert record.employee == employee


@pytest.mark.django_db
def test_crafted_author_field_is_ignored(
    client, supervisor, other_supervisor, employee
):
    client.force_login(supervisor)

    client.post(
        reverse("coaching:new"),
        form_data(employee, action="draft", author=other_supervisor.pk),
    )

    assert CoachingRecord.objects.get().author == supervisor


@pytest.mark.django_db
def test_supervisor_cannot_create_for_another_team(
    client, supervisor, other_supervisor
):
    outsider = make_user("emp-beta", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    client.force_login(supervisor)

    response = client.post(reverse("coaching:new"), form_data(outsider, action="draft"))

    assert response.status_code == 200
    assert "employee" in response.context["form"].errors
    assert not CoachingRecord.objects.exists()


@pytest.mark.django_db
def test_supervisor_cannot_create_for_an_inactive_employee(
    client, supervisor, employee
):
    employee.is_active = False
    employee.save()
    client.force_login(supervisor)

    client.post(reverse("coaching:new"), form_data(employee, action="draft"))

    assert not CoachingRecord.objects.exists()


@pytest.mark.django_db
def test_employee_cannot_create_records(client, employee):
    client.force_login(employee)

    assert client.get(reverse("coaching:new")).status_code == 403
    response = client.post(reverse("coaching:new"), form_data(employee, action="share"))
    assert response.status_code == 403
    assert not CoachingRecord.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("status", [s.value for s in CoachingRecord.Status])
def test_supervisor_edits_unacknowledged_records_and_author_stays(
    client, supervisor, employee, status
):
    record = make_coaching_record(employee, author=supervisor, status=status)
    client.force_login(supervisor)

    response = client.post(
        reverse("coaching:edit", args=[record.pk]),
        form_data(notes="Corrected notes.", record_type="check_in"),
    )

    assert response.status_code == 302
    record.refresh_from_db()
    assert record.notes == "Corrected notes."
    assert record.record_type == CoachingRecord.RecordType.CHECK_IN
    assert record.status == status
    assert record.author == supervisor


@pytest.mark.django_db
@pytest.mark.parametrize("status", [s.value for s in CoachingRecord.Status])
def test_supervisor_deletes_unacknowledged_records(
    client, supervisor, employee, status
):
    record = make_coaching_record(employee, author=supervisor, status=status)
    client.force_login(supervisor)

    response = client.post(reverse("coaching:delete", args=[record.pk]))

    assert response.status_code == 302
    assert not CoachingRecord.objects.filter(pk=record.pk).exists()


@pytest.mark.django_db
def test_sharing_twice_is_refused(client, supervisor, employee):
    record = make_coaching_record(
        employee, author=supervisor, status=CoachingRecord.Status.SHARED
    )
    client.force_login(supervisor)

    response = client.post(reverse("coaching:share", args=[record.pk]))

    assert response.status_code == 403


@pytest.mark.django_db
def test_share_requires_post(client, supervisor, employee):
    record = make_coaching_record(employee, author=supervisor)
    client.force_login(supervisor)

    assert client.get(reverse("coaching:share", args=[record.pk])).status_code == 405
    record.refresh_from_db()
    assert record.is_draft


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["coaching:edit", "coaching:delete"])
def test_employee_cannot_edit_or_delete_shared_record(
    client, supervisor, employee, url_name
):
    record = make_coaching_record(
        employee, author=supervisor, status=CoachingRecord.Status.SHARED
    )
    client.force_login(employee)

    response = client.post(reverse(url_name, args=[record.pk]), form_data())

    assert response.status_code == 403
    record.refresh_from_db()
    assert record.notes == "Original discussion notes."


@pytest.mark.django_db
@pytest.mark.parametrize("record_type", CoachingRecord.RecordType.values)
def test_every_type_follows_the_same_lifecycle(
    client, supervisor, employee, record_type
):
    client.force_login(supervisor)
    client.post(
        reverse("coaching:new"),
        form_data(employee, action="draft", record_type=record_type),
    )
    record = CoachingRecord.objects.get()
    client.post(reverse("coaching:share", args=[record.pk]))

    client.force_login(employee)
    client.post(reverse("coaching:acknowledge", args=[record.pk]), {"comment": "OK"})

    client.force_login(supervisor)
    refused = client.post(reverse("coaching:edit", args=[record.pk]), form_data())
    record.refresh_from_db()
    assert record.is_acknowledged
    assert refused.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("status_filter", "expected"),
    [
        ("draft", {"draft"}),
        ("awaiting", {"shared"}),
        ("acknowledged", {"acknowledged"}),
        ("all", {"draft", "shared", "acknowledged"}),
    ],
)
def test_list_status_filter(client, supervisor, employee, status_filter, expected):
    records = {
        "draft": make_coaching_record(employee, author=supervisor),
        "shared": make_coaching_record(
            employee, author=supervisor, status=CoachingRecord.Status.SHARED
        ),
        "acknowledged": make_coaching_record(
            employee, author=supervisor, acknowledged=True
        ),
    }
    client.force_login(supervisor)

    response = client.get(reverse("coaching:list"), {"status": status_filter})

    shown = {name for name, r in records.items() if r in response.context["records"]}
    assert shown == expected
