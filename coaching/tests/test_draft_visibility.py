import pytest
from django.urls import reverse

from coaching.models import CoachingRecord
from conftest import make_coaching_record


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["coaching:detail", "coaching:acknowledge"])
def test_employee_direct_link_to_own_draft_returns_404_until_shared(
    client, supervisor, employee, url_name
):
    record = make_coaching_record(employee, author=supervisor)  # a draft
    url = reverse(url_name, args=[record.pk])
    client.force_login(employee)

    assert client.get(url).status_code == 404

    CoachingRecord.objects.filter(pk=record.pk).update(
        status=CoachingRecord.Status.SHARED
    )
    assert client.get(url).status_code == 200


@pytest.fixture
def draft(supervisor, employee):
    return make_coaching_record(
        employee, author=supervisor, notes="Unfinished draft text."
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    [
        lambda draft: reverse("coaching:list"),
        lambda draft: reverse("coaching:list") + "?status=draft",
        lambda draft: (
            reverse("employees:detail", args=[draft.employee.pk]) + "?tab=coaching"
        ),
    ],
    ids=["list", "list-draft-filter", "profile-tab"],
)
def test_employee_lists_never_show_drafts(client, employee, draft, path):
    client.force_login(employee)

    response = client.get(path(draft))

    assert response.status_code == 200
    assert reverse("coaching:detail", args=[draft.pk]) not in response.text
    assert "Unfinished draft text." not in response.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name", ["coaching:acknowledge", "coaching:share", "coaching:edit"]
)
def test_employee_crafted_post_to_own_draft_returns_404(
    client, employee, draft, url_name
):
    client.force_login(employee)

    response = client.post(
        reverse(url_name, args=[draft.pk]), {"comment": "Sneaky acknowledgment."}
    )

    assert response.status_code == 404
    draft.refresh_from_db()
    assert draft.is_draft
    assert draft.acknowledged_at is None
    assert draft.employee_comment == ""


@pytest.mark.django_db
def test_employee_crafted_delete_of_own_draft_returns_404(client, employee, draft):
    client.force_login(employee)

    response = client.post(reverse("coaching:delete", args=[draft.pk]))

    assert response.status_code == 404
    assert CoachingRecord.objects.filter(pk=draft.pk).exists()


@pytest.mark.django_db
def test_current_supervisor_still_sees_drafts(client, supervisor, draft):
    client.force_login(supervisor)
    detail_url = reverse("coaching:detail", args=[draft.pk])

    assert client.get(detail_url).status_code == 200
    for path in (
        reverse("coaching:list"),
        reverse("coaching:list") + "?status=draft",
        reverse("employees:detail", args=[draft.employee.pk]) + "?tab=coaching",
    ):
        assert detail_url in client.get(path).text


@pytest.mark.django_db
def test_other_supervisor_cannot_reach_draft(client, other_supervisor, draft):
    client.force_login(other_supervisor)

    assert client.get(reverse("coaching:detail", args=[draft.pk])).status_code == 404


@pytest.mark.django_db
def test_shared_record_appears_in_employee_list_and_profile_tab(
    client, supervisor, employee, draft
):
    client.force_login(supervisor)
    client.post(reverse("coaching:share", args=[draft.pk]))
    client.force_login(employee)
    detail_url = reverse("coaching:detail", args=[draft.pk])

    assert detail_url in client.get(reverse("coaching:list")).text
    profile_tab = reverse("employees:detail", args=[employee.pk]) + "?tab=coaching"
    assert detail_url in client.get(profile_tab).text
