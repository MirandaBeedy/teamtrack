import datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone

from coaching import services
from coaching.models import CoachingRecord
from conftest import make_coaching_record

DAY = datetime.date(2026, 12, 1)


@pytest.mark.django_db
def test_model_rejects_follow_up_before_conversation(supervisor, employee):
    with pytest.raises(ValidationError) as error:
        make_coaching_record(
            employee,
            author=supervisor,
            conversation_date=DAY,
            follow_up_date=DAY - datetime.timedelta(days=1),
        )

    assert "follow_up_date" in error.value.message_dict


@pytest.mark.django_db
def test_follow_up_on_the_conversation_date_is_allowed(supervisor, employee):
    record = make_coaching_record(
        employee, author=supervisor, conversation_date=DAY, follow_up_date=DAY
    )

    assert record.follow_up_date == DAY


@pytest.mark.django_db
def test_service_rejects_follow_up_before_conversation(supervisor, employee):
    with pytest.raises(ValidationError):
        services.create_record(
            supervisor,
            employee,
            record_type=CoachingRecord.RecordType.CHECK_IN,
            conversation_date=DAY,
            notes="Notes.",
            follow_up_date=DAY - datetime.timedelta(days=3),
        )
    assert not CoachingRecord.objects.exists()


@pytest.mark.django_db
def test_form_shows_follow_up_error_on_the_field(client, supervisor, employee):
    client.force_login(supervisor)

    response = client.post(
        reverse("coaching:new"),
        {
            "employee": employee.pk,
            "record_type": CoachingRecord.RecordType.COACHING,
            "conversation_date": "2026-12-01",
            "notes": "Notes.",
            "follow_up_date": "2026-11-30",
            "action": "draft",
        },
    )

    assert response.status_code == 200
    assert "follow_up_date" in response.context["form"].errors
    assert not CoachingRecord.objects.exists()


@pytest.mark.django_db
def test_edit_cannot_move_follow_up_before_conversation(supervisor, employee):
    record = make_coaching_record(employee, author=supervisor, conversation_date=DAY)

    with pytest.raises(ValidationError):
        services.update_record(record, follow_up_date=DAY - datetime.timedelta(days=1))


def test_there_are_exactly_four_record_types():
    assert CoachingRecord.RecordType.labels == [
        "Coaching",
        "Positive Feedback",
        "Corrective Feedback",
        "Check-in",
    ]


@pytest.mark.django_db
def test_database_refuses_an_acknowledged_draft(supervisor, employee):
    record = make_coaching_record(employee, author=supervisor)

    with pytest.raises(IntegrityError):
        CoachingRecord.objects.filter(pk=record.pk).update(
            acknowledged_at=timezone.now()
        )
