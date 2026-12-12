"""Deactivation ends the employee's existing sign-ins for good.

An approved security requirement added in Phase 8, beyond the PRD's "login is
refused": Django alone only blocks an inactive user's sessions, so they would
work again after reactivation. Deactivation (by a supervisor or in admin)
must delete every authenticated session the employee has, and nothing else.
"""

from unittest.mock import patch

import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.test import Client
from django.urls import reverse

from accounts.models import Profile
from accounts.tests.test_admin_transfer import admin_change_data, save_in_admin
from conftest import make_user
from scheduling.models import TrainingSession


def signed_in(user):
    """A browser signed in as ``user``, and its session key."""
    browser = Client()
    browser.force_login(user)
    return browser, browser.session.session_key


def exists(key):
    return Session.objects.filter(session_key=key).exists()


def reaches_dashboard(browser):
    return browser.get(reverse("dashboard:home")).status_code == 200


@pytest.fixture
def other_employee(other_supervisor):
    return make_user("emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor)


@pytest.fixture
def browsers(supervisor, employee, teammate, other_employee):
    """Two sign-ins for the employee, plus sessions that must survive."""
    laptop, laptop_key = signed_in(employee)
    phone, phone_key = signed_in(employee)
    anonymous = SessionStore()
    anonymous["theme"] = "corporate"
    anonymous.create()
    others = {
        name: signed_in(user)
        for name, user in (
            ("supervisor", supervisor),
            ("teammate", teammate),
            ("other_employee", other_employee),
        )
    }
    return {
        "employee": [(laptop, laptop_key), (phone, phone_key)],
        "others": others,
        "anonymous_key": anonymous.session_key,
    }


def assert_employee_sessions_ended(browsers):
    for browser, key in browsers["employee"]:
        assert not exists(key)
        assert not reaches_dashboard(browser)


def assert_other_sessions_kept(browsers):
    for browser, key in browsers["others"].values():
        assert exists(key)
        assert reaches_dashboard(browser)
    assert exists(browsers["anonymous_key"])


def deactivate_as_supervisor(supervisor, employee):
    client = Client()
    client.force_login(supervisor)
    return client.post(reverse("employees:deactivate", args=[employee.pk]))


@pytest.mark.django_db
def test_supervisor_deactivation_ends_only_the_employees_sessions(
    supervisor, employee, browsers
):
    password_hash = employee.password
    must_change = employee.profile.must_change_password

    deactivate_as_supervisor(supervisor, employee)

    assert_employee_sessions_ended(browsers)
    assert_other_sessions_kept(browsers)
    employee.refresh_from_db()
    assert employee.password == password_hash
    assert employee.profile.must_change_password == must_change


@pytest.mark.django_db
@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"is_active": False}, id="deactivation"),
        pytest.param({"is_active": False, "profile_supervisor": "other"}, id="both"),
    ],
)
def test_admin_deactivation_ends_only_the_employees_sessions(
    client, site_admin, other_supervisor, employee, browsers, changes
):
    if "profile_supervisor" in changes:
        changes = {**changes, "profile_supervisor": str(other_supervisor.pk)}

    save_in_admin(client, site_admin, employee, **changes)

    assert_employee_sessions_ended(browsers)
    assert_other_sessions_kept(browsers)
    # The administrator's own session is untouched too.
    assert client.get(reverse("admin:index")).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"profile_supervisor": "other"}, id="transfer-only"),
        pytest.param({"profile_job_title": "Senior Analyst"}, id="unrelated-edit"),
    ],
)
def test_admin_changes_without_deactivation_keep_every_session(
    client, site_admin, other_supervisor, employee, browsers, changes
):
    if "profile_supervisor" in changes:
        changes = {"profile_supervisor": str(other_supervisor.pk)}

    save_in_admin(client, site_admin, employee, **changes)

    for browser, key in browsers["employee"]:
        assert exists(key)
        assert reaches_dashboard(browser)
    assert_other_sessions_kept(browsers)


@pytest.mark.django_db
def test_reactivation_restores_no_session_and_requires_a_fresh_sign_in(
    client, site_admin, supervisor, employee, browsers
):
    deactivate_as_supervisor(supervisor, employee)
    employee.refresh_from_db()

    save_in_admin(client, site_admin, employee, is_active=True)

    for browser, _key in browsers["employee"]:
        response = browser.get(reverse("dashboard:home"))
        assert response.status_code == 302
        assert response.url.startswith(reverse("accounts:login"))
    fresh = Client()
    assert fresh.login(username=employee.username, password="emp-alpha-pass-123")
    assert reaches_dashboard(fresh)


@pytest.mark.django_db
def test_a_failed_supervisor_deactivation_keeps_every_session(
    supervisor, employee, browsers, sessions
):
    with patch.object(TrainingSession, "save", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            deactivate_as_supervisor(supervisor, employee)

    employee.refresh_from_db()
    assert employee.is_active
    for browser, key in browsers["employee"]:
        assert exists(key)
        assert reaches_dashboard(browser)
    assert_other_sessions_kept(browsers)


@pytest.mark.django_db
def test_a_failed_admin_deactivation_keeps_every_session(
    client, site_admin, employee, browsers, sessions
):
    client.force_login(site_admin)
    with patch.object(TrainingSession, "save", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            client.post(
                reverse("admin:auth_user_change", args=[employee.pk]),
                admin_change_data(employee, is_active=False),
            )

    employee.refresh_from_db()
    assert employee.is_active
    for browser, key in browsers["employee"]:
        assert exists(key)
        assert reaches_dashboard(browser)


@pytest.mark.django_db
def test_unreadable_session_rows_are_skipped_safely(employee, browsers):
    from datetime import timedelta

    from django.utils import timezone

    from accounts import services

    future = timezone.now() + timedelta(days=1)
    corrupted = Session.objects.create(
        session_key="c" * 32, session_data="not-a-signed-session", expire_date=future
    )

    assert services.end_user_sessions(employee) == 2

    assert exists(corrupted.session_key)
    assert_other_sessions_kept(browsers)
    assert services.end_user_sessions(employee) == 0
