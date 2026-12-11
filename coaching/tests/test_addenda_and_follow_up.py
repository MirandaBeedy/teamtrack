import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from coaching.models import CoachingAddendum, CoachingRecord
from coaching.urls import urlpatterns
from conftest import make_coaching_record


@pytest.fixture
def acknowledged(supervisor, employee):
    today = timezone.localdate()
    return make_coaching_record(
        employee,
        author=supervisor,
        acknowledged=True,
        conversation_date=today - datetime.timedelta(days=7),
        follow_up_date=today,
    )


def snapshot(record):
    record.refresh_from_db()
    return (
        record.record_type,
        record.conversation_date,
        record.notes,
        record.expectations,
        record.follow_up_date,
        record.acknowledged_at,
        record.employee_comment,
        record.author_id,
    )


@pytest.mark.django_db
def test_supervisor_adds_dated_attributed_addendum(client, supervisor, acknowledged):
    before = snapshot(acknowledged)
    client.force_login(supervisor)

    response = client.post(
        reverse("coaching:add_addendum", args=[acknowledged.pk]),
        {"text": "Correction: the call was on Tuesday."},
    )

    assert response.status_code == 302
    addendum = CoachingAddendum.objects.get()
    assert addendum.record == acknowledged
    assert addendum.author == supervisor
    assert addendum.text == "Correction: the call was on Tuesday."
    assert addendum.created_at is not None
    assert snapshot(acknowledged) == before
    detail = client.get(reverse("coaching:detail", args=[acknowledged.pk])).text
    assert "Correction: the call was on Tuesday." in detail


@pytest.mark.django_db
def test_addendum_on_unacknowledged_record_is_refused(client, supervisor, employee):
    record = make_coaching_record(
        employee, author=supervisor, status=CoachingRecord.Status.SHARED
    )
    client.force_login(supervisor)

    response = client.post(
        reverse("coaching:add_addendum", args=[record.pk]), {"text": "Note."}
    )

    assert response.status_code == 403
    assert not CoachingAddendum.objects.exists()


@pytest.mark.django_db
def test_employee_cannot_add_addenda(client, employee, acknowledged):
    client.force_login(employee)

    response = client.post(
        reverse("coaching:add_addendum", args=[acknowledged.pk]), {"text": "Mine."}
    )

    assert response.status_code == 403
    assert not CoachingAddendum.objects.exists()


def test_no_route_edits_or_deletes_addenda():
    addendum_routes = [
        str(p.pattern) for p in urlpatterns if "addend" in str(p.pattern)
    ]

    assert addendum_routes == ["<int:pk>/addenda/new/"]


@pytest.mark.django_db
def test_follow_up_completion_records_who_and_when_and_adds_addendum(
    client, supervisor, acknowledged
):
    before = snapshot(acknowledged)
    client.force_login(supervisor)

    response = client.post(
        reverse("coaching:complete_follow_up", args=[acknowledged.pk])
    )

    assert response.status_code == 302
    acknowledged.refresh_from_db()
    assert acknowledged.follow_up_completed_by == supervisor
    assert acknowledged.follow_up_completed_at is not None
    assert not acknowledged.follow_up_due
    addendum = CoachingAddendum.objects.get(record=acknowledged)
    assert addendum.author == supervisor
    assert "marked complete by" in addendum.text
    assert snapshot(acknowledged) == before


@pytest.mark.django_db
def test_follow_up_can_be_completed_only_once(client, supervisor, acknowledged):
    client.force_login(supervisor)
    url = reverse("coaching:complete_follow_up", args=[acknowledged.pk])
    client.post(url)

    assert client.post(url).status_code == 403
    assert CoachingAddendum.objects.count() == 1


@pytest.mark.django_db
def test_employee_cannot_complete_follow_up(client, employee, acknowledged):
    client.force_login(employee)

    response = client.post(
        reverse("coaching:complete_follow_up", args=[acknowledged.pk])
    )

    assert response.status_code == 403
    acknowledged.refresh_from_db()
    assert acknowledged.follow_up_completed_at is None


@pytest.mark.django_db
@pytest.mark.parametrize("case", ["draft", "no-follow-up-date"])
def test_follow_up_completion_refused_without_a_shared_follow_up(
    client, supervisor, employee, case
):
    if case == "draft":
        record = make_coaching_record(
            employee, author=supervisor, follow_up_date=timezone.localdate()
        )
    else:
        record = make_coaching_record(employee, author=supervisor, acknowledged=True)
    client.force_login(supervisor)

    response = client.post(reverse("coaching:complete_follow_up", args=[record.pk]))

    assert response.status_code == 403
    assert not CoachingAddendum.objects.exists()


@pytest.mark.django_db
def test_follow_up_due_filter_lists_due_and_past_uncompleted(
    client, supervisor, employee, acknowledged
):
    today = timezone.localdate()
    future = make_coaching_record(
        employee,
        author=supervisor,
        status=CoachingRecord.Status.SHARED,
        follow_up_date=today + datetime.timedelta(days=3),
    )
    client.force_login(supervisor)

    listed = client.get(reverse("coaching:list"), {"status": "follow_up_due"})

    assert list(listed.context["records"]) == [acknowledged]
    assert future not in listed.context["records"]
