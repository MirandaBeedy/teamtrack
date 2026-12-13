"""Supervisor dashboard: team roster, My Drafts and deactivated employees."""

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
    make_user,
)

HOME = reverse("dashboard:home")


def shared(employee, author, **fields):
    return make_coaching_record(
        employee, author, status=CoachingRecord.Status.SHARED, **fields
    )


@pytest.mark.django_db
def test_roster_counts_match_their_linked_lists(client, supervisor, employee):
    course = make_course(supervisor)
    make_assignment(employee, course, supervisor, due_date=timezone.localdate())
    make_assignment(
        employee,
        make_course(supervisor, title="Done"),
        supervisor,
        due_date=timezone.localdate(),
        completed_at=timezone.now(),
    )
    make_goal(employee, supervisor)
    make_goal(employee, supervisor, title="Second goal")
    make_goal(employee, supervisor, title="Closed", status="completed")
    shared(employee, supervisor)
    make_coaching_record(employee, supervisor, acknowledged=True)
    make_coaching_record(employee, supervisor)  # draft
    client.force_login(supervisor)

    html = client.get(HOME).text
    [person] = client.get(HOME).context["roster"]
    links = {
        "training": f"{reverse('training:assignment_list')}?employee={employee.pk}",
        "goals": f"{reverse('goals:list')}?employee={employee.pk}",
        "coaching": (
            f"{reverse('coaching:list')}?status=awaiting&employee={employee.pk}"
        ),
    }
    listed = {k: client.get(url).context["paginator"].count for k, url in links.items()}

    assert (person.open_training, person.active_goals, person.unacknowledged) == (
        1,
        2,
        1,
    )
    assert listed == {"training": 1, "goals": 2, "coaching": 1}
    assert reverse("employees:detail", args=[employee.pk]) in html
    assert links["coaching"].replace("&", "&amp;") in html


@pytest.mark.django_db
def test_roster_lists_only_the_supervisors_active_employees(
    client, supervisor, other_supervisor, employee
):
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    departed.is_active = False
    departed.save()
    make_user("emp-other", Profile.Role.EMPLOYEE, supervisor=other_supervisor)
    client.force_login(supervisor)

    roster = client.get(HOME).context["roster"]

    assert [p.username for p in roster] == ["emp-alpha"]


@pytest.mark.django_db
def test_my_drafts_lists_only_my_own_drafts_for_active_employees(
    client, supervisor, other_supervisor, employee
):
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    mine = make_coaching_record(employee, supervisor, notes="Mine")
    shared(employee, supervisor, notes="Already shared")
    make_coaching_record(departed, supervisor, notes="Departed draft")
    departed.is_active = False
    departed.save()
    # A previous supervisor's draft about a transferred employee isn't "mine".
    make_coaching_record(employee, other_supervisor, notes="Not mine")
    client.force_login(supervisor)

    response = client.get(HOME)

    assert [r.pk for r in response.context["drafts"]] == [mine.pk]
    assert reverse("coaching:detail", args=[mine.pk]) in response.text


@pytest.mark.django_db
def test_deactivated_employees_drop_off_every_supervisor_section(
    client, supervisor, employee
):
    departed = make_user("emp-departed", Profile.Role.EMPLOYEE, supervisor=supervisor)
    yesterday = timezone.localdate() - timedelta(days=1)
    make_assignment(departed, make_course(supervisor), supervisor, due_date=yesterday)
    make_goal(departed, supervisor, target_date=yesterday)
    shared(departed, supervisor, conversation_date=yesterday, follow_up_date=yesterday)
    departed.is_active = False
    departed.save()
    client.force_login(supervisor)

    context = client.get(HOME).context

    assert [a.count for a in context["needs_attention"]] == [0, 0, 0, 0, 0]
    assert [p.username for p in context["roster"]] == ["emp-alpha"]


@pytest.mark.django_db
def test_supervisor_dashboard_shows_every_section(client, supervisor):
    client.force_login(supervisor)

    html = client.get(HOME).text

    for heading in ["Needs Attention", "This Week", "Team roster", "My Drafts"]:
        assert heading in html
