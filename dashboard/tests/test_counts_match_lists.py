"""Each Needs Attention count matches the list it links to.

Both sides use the same scoping, and deactivated employees are left out of
both: another team's and a departed employee's items never count.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from coaching.models import CoachingRecord
from conftest import (
    make_assignment,
    make_coaching_record,
    make_course,
    make_goal,
    make_session,
    make_user,
)

HOME = reverse("dashboard:home")


def overdue_items(supervisor, employee, course):
    """One item in every Needs Attention category for ``employee``."""
    today = timezone.localdate()
    now = timezone.now()
    make_assignment(employee, course, supervisor, due_date=today - timedelta(days=1))
    make_goal(employee, supervisor, target_date=today - timedelta(days=1))
    make_coaching_record(
        employee, supervisor, status=CoachingRecord.Status.SHARED
    )  # awaiting acknowledgment
    make_coaching_record(
        employee,
        supervisor,
        acknowledged=True,
        conversation_date=today - timedelta(days=5),
        follow_up_date=today - timedelta(days=1),
    )  # follow-up due
    make_session(
        supervisor,
        [employee],
        now - timedelta(hours=3),
        now - timedelta(hours=2),
    )  # ended, still Pending


@pytest.mark.django_db
def test_every_needs_attention_count_matches_its_linked_list(
    client, supervisor, other_supervisor, employee
):
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    outsider = make_user("emp-out", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    for owner, person in (
        (supervisor, employee),
        (supervisor, departed),
        (other_supervisor, outsider),
    ):
        overdue_items(owner, person, make_course(owner, title=f"Course {person}"))
    departed.is_active = False
    departed.save()
    client.force_login(supervisor)

    categories = client.get(HOME).context["needs_attention"]

    assert [c.key for c in categories] == [
        "overdue_training",
        "overdue_goals",
        "awaiting_acknowledgment",
        "follow_ups_due",
        "sessions_need_attendance",
    ]
    # (category, dashboard count, linked list count): one each, and equal.
    results = [
        (c.key, c.count, client.get(c.url).context["paginator"].count)
        for c in categories
    ]
    assert results == [(c.key, 1, 1) for c in categories]
