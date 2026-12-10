"""Phase 1 configuration that later phases rely on."""

from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection
from django.urls import reverse


def test_time_zone_is_central_and_aware():
    assert settings.TIME_ZONE == "America/Chicago"
    assert settings.USE_TZ is True


def test_sqlite_uses_immediate_transactions_without_per_request_atomic():
    db = settings.DATABASES["default"]
    assert db["OPTIONS"]["transaction_mode"] == "IMMEDIATE"
    assert db["OPTIONS"]["timeout"] == 20
    assert db["ATOMIC_REQUESTS"] is False


@pytest.mark.django_db
def test_sqlite_connection_actually_begins_immediate():
    connection.ensure_connection()
    assert connection.transaction_mode == "IMMEDIATE"


def test_due_soon_window_is_seven_days():
    assert settings.DUE_SOON_DAYS == 7


def test_all_six_feature_apps_are_installed():
    for app in ("accounts", "coaching", "training", "goals", "scheduling", "dashboard"):
        assert app in settings.INSTALLED_APPS


def test_htmx_is_a_local_pinned_2_0_x_file():
    htmx = Path(settings.BASE_DIR, "assets", "js", "htmx.min.js").read_text()
    assert 'version:"2.0.11"' in htmx


@pytest.mark.django_db
def test_base_layout_loads_local_htmx_with_history_safeguard_and_csrf(client):
    html = client.get(reverse("accounts:login")).text

    assert 'src="/static/js/htmx.min.js"' in html
    assert "unpkg" not in html and "cdn" not in html.lower()
    assert '"historyRestoreAsHxRequest": false' in html
    assert "X-CSRFToken" in html
    assert 'href="/static/css/tailwind.css"' in html
