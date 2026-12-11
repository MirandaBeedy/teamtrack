import pytest
from django.urls import reverse

from coaching.models import CoachingRecord
from conftest import make_coaching_record


@pytest.mark.django_db
def test_employee_acknowledges_once_and_the_comment_locks(client, supervisor, employee):
    record = make_coaching_record(
        employee, author=supervisor, status=CoachingRecord.Status.SHARED
    )
    url = reverse("coaching:acknowledge", args=[record.pk])
    client.force_login(employee)

    first = client.post(url, {"comment": "I disagree with the second point."})

    assert first.status_code == 302
    record.refresh_from_db()
    assert record.acknowledged_at is not None
    assert record.employee_comment == "I disagree with the second point."
    acknowledged_at = record.acknowledged_at

    # A second, crafted acknowledgment tries to rewrite the comment.
    second = client.post(url, {"comment": "Actually, I agree with everything."})

    assert second.status_code == 403
    record.refresh_from_db()
    assert record.employee_comment == "I disagree with the second point."
    assert record.acknowledged_at == acknowledged_at


@pytest.fixture
def shared(supervisor, employee):
    return make_coaching_record(
        employee, author=supervisor, status=CoachingRecord.Status.SHARED
    )


@pytest.mark.django_db
def test_acknowledge_page_states_receipt_not_agreement(client, employee, shared):
    client.force_login(employee)

    response = client.get(reverse("coaching:acknowledge", args=[shared.pk]))

    assert response.status_code == 200
    assert "confirms that you received and reviewed this record" in response.text
    assert "It does not mean you agree with it." in response.text


@pytest.mark.django_db
def test_acknowledging_without_a_comment_is_allowed(client, employee, shared):
    client.force_login(employee)

    response = client.post(reverse("coaching:acknowledge", args=[shared.pk]))

    assert response.status_code == 302
    shared.refresh_from_db()
    assert shared.is_acknowledged
    assert shared.employee_comment == ""


@pytest.mark.django_db
def test_acknowledge_page_is_refused_after_acknowledgment(client, employee, shared):
    client.force_login(employee)
    client.post(reverse("coaching:acknowledge", args=[shared.pk]), {"comment": "x"})

    response = client.get(reverse("coaching:acknowledge", args=[shared.pk]))

    assert response.status_code == 403


@pytest.mark.django_db
def test_supervisor_cannot_acknowledge_for_the_employee(client, supervisor, shared):
    client.force_login(supervisor)

    response = client.post(
        reverse("coaching:acknowledge", args=[shared.pk]), {"comment": "Forged."}
    )

    assert response.status_code == 403
    shared.refresh_from_db()
    assert not shared.is_acknowledged


@pytest.mark.django_db
def test_employee_cannot_acknowledge_a_teammates_record(client, supervisor, shared):
    from accounts.models import Profile
    from conftest import make_user

    teammate = make_user("emp-alpha2", Profile.Role.EMPLOYEE, supervisor=supervisor)
    client.force_login(teammate)

    response = client.post(reverse("coaching:acknowledge", args=[shared.pk]))

    assert response.status_code == 404
    shared.refresh_from_db()
    assert not shared.is_acknowledged


@pytest.mark.django_db
def test_detail_page_shows_acknowledgment_and_locked_comment(
    client, supervisor, employee
):
    record = make_coaching_record(employee, author=supervisor, acknowledged=True)
    client.force_login(supervisor)

    text = client.get(reverse("coaching:detail", args=[record.pk])).text

    assert "I reviewed this." in text
    assert "receipt and review, not agreement" in text
