"""Sign-in, onboarding and sign-out flows with CSRF checks enforced.

Each POST uses the token from the page the browser last rendered, as a real
browser does, so these tests catch any flow that rotates or loses the token.
"""

import re

import pytest
from django.test import Client
from django.urls import reverse

from conftest import User

TOKEN = re.compile(r'name="csrfmiddlewaretoken" value="([^"]+)"')


def token_from(response):
    match = TOKEN.search(response.text)
    assert match, "page has no CSRF token"
    return match.group(1)


def sign_in(client, username, password):
    page = client.get(reverse("accounts:login"))
    return client.post(
        reverse("accounts:login"),
        {
            "username": username,
            "password": password,
            "csrfmiddlewaretoken": token_from(page),
        },
        follow=True,
    )


def sign_out_from(client, page):
    return client.post(
        reverse("accounts:logout"), {"csrfmiddlewaretoken": token_from(page)}
    )


@pytest.mark.django_db
def test_onboarding_and_first_sign_in_flow_never_fails_csrf(supervisor):
    browser = Client(enforce_csrf_checks=True)

    # Morgan signs in, adds Jamie and signs out from the password page.
    sign_in(browser, "sup-alpha", "sup-alpha-pass-123")
    form = browser.get(reverse("employees:new"))
    shown = browser.post(
        reverse("employees:new"),
        {
            "csrfmiddlewaretoken": token_from(form),
            "username": "jparker",
            "first_name": "Jamie",
            "last_name": "Parker",
            "email": "jparker@example.com",
            "employee_id": "E-JP",
            "job_title": "Support Specialist",
        },
    )
    temporary = shown.context["temporary_password"]
    assert sign_out_from(browser, shown).status_code == 302

    # Jamie signs in with the temporary password and is sent to change it.
    change_page = sign_in(browser, "jparker", temporary)
    assert change_page.redirect_chain[-1][0] == reverse("accounts:password_change")

    # Signing out from the forced change page works.
    assert sign_out_from(browser, change_page).status_code == 302

    # Jamie signs in again, changes the password, then signs out.
    change_page = sign_in(browser, "jparker", temporary)
    dashboard = browser.post(
        reverse("accounts:password_change"),
        {
            "csrfmiddlewaretoken": token_from(change_page),
            "old_password": temporary,
            "new_password1": "a-Fresh-choice-91",
            "new_password2": "a-Fresh-choice-91",
        },
        follow=True,
    )
    assert dashboard.status_code == 200
    response = sign_out_from(browser, dashboard)
    assert response.status_code == 302
    assert "_auth_user_id" not in browser.session


@pytest.mark.django_db
def test_reset_password_flow_never_fails_csrf(supervisor, employee):
    browser = Client(enforce_csrf_checks=True)
    sign_in(browser, "sup-alpha", "sup-alpha-pass-123")
    confirm = browser.get(reverse("employees:reset_password", args=[employee.pk]))

    shown = browser.post(
        reverse("employees:reset_password", args=[employee.pk]),
        {
            "csrfmiddlewaretoken": token_from(confirm),
            "token": confirm.context["token"],
        },
    )

    assert shown.status_code == 200
    assert sign_out_from(browser, shown).status_code == 302


@pytest.mark.django_db
def test_signing_out_from_a_page_rendered_before_another_sign_in_is_refused(
    supervisor, employee
):
    """Two tabs in one browser share cookies. Signing in on one rotates the
    CSRF token, so a form left open on the other is out of date."""
    browser = Client(enforce_csrf_checks=True)
    old_tab = sign_in(browser, "sup-alpha", "sup-alpha-pass-123")

    sign_in(browser, "emp-alpha", "emp-alpha-pass-123")  # in another tab
    response = sign_out_from(browser, old_tab)

    # Still refused: nothing about the CSRF check is relaxed.
    assert response.status_code == 403
    assert "_auth_user_id" in browser.session
    # The explanation page offers a sign-out that works.
    assert "This page was out of date" in response.text
    assert sign_out_from(browser, response).status_code == 302
    assert "_auth_user_id" not in browser.session


@pytest.mark.django_db
def test_a_refused_form_without_any_token_still_gets_403(supervisor):
    browser = Client(enforce_csrf_checks=True)
    sign_in(browser, "sup-alpha", "sup-alpha-pass-123")
    users_before = User.objects.count()

    response = browser.post(
        reverse("employees:new"),
        {
            "username": "x",
            "first_name": "X",
            "last_name": "Y",
            "email": "x@example.com",
            "employee_id": "E-X",
            "job_title": "Analyst",
        },
    )

    assert response.status_code == 403
    assert "This page was out of date" in response.text
    assert "Sign out now" not in response.text
    assert User.objects.count() == users_before
