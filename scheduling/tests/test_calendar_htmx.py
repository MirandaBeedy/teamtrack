"""Calendar views: full page, htmx partial and history restore (research R5)."""

import pytest
from django.urls import reverse
from django.utils.cache import has_vary_header

AGENDA = reverse("calendar:agenda")

HX = {"HX-Request": "true"}
RESTORE = {"HX-Request": "true", "HX-History-Restore-Request": "true"}


def is_full_page(response):
    return "<html" in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("headers", "full_page"),
    [
        ({}, True),
        (HX, False),
        (RESTORE, True),
    ],
    ids=["plain request", "htmx request", "history restore"],
)
def test_partial_only_for_htmx_requests_that_are_not_history_restores(
    client, supervisor, headers, full_page
):
    client.force_login(supervisor)

    response = client.get(AGENDA, headers=headers)

    assert response.status_code == 200
    assert is_full_page(response) is full_page
    assert "data-calendar-content" in response.content.decode()
    assert has_vary_header(response, "HX-Request")
    assert has_vary_header(response, "HX-History-Restore-Request")
