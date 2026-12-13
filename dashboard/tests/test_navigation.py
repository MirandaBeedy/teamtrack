"""Responsive navigation: one link list, a wide menu and a narrow dropdown."""

import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_the_links_render_in_both_menus_with_account_actions(client, supervisor):
    client.force_login(supervisor)

    html = client.get(reverse("dashboard:home")).text

    assert html.count(f'href="{reverse("goals:list")}"') == 2
    assert '<details class="dropdown xl:hidden">' in html
    assert f'action="{reverse("accounts:logout")}"' in html
    assert ">Change password</a>" in html


@pytest.mark.django_db
def test_signed_out_pages_show_no_menus(client):
    html = client.get(reverse("accounts:login")).text

    assert "dropdown xl:hidden" not in html
    assert ">Sign out" not in html
