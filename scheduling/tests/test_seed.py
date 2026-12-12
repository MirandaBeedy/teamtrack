from collections import Counter
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from scheduling.models import SessionAttendee, TrainingSession

A = SessionAttendee.Attendance


def run_seed():
    out, err = StringIO(), StringIO()
    call_command("seed", stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


@pytest.mark.django_db
def test_seed_adds_sessions_for_every_scenario():
    out, err = run_seed()

    sessions = TrainingSession.objects.with_attendee_count()
    assert "Uptraining sessions: 12 created" in out
    assert "session" not in err
    active = sessions.active()
    # Individual and group, past and future.
    assert active.of_type("individual").ended().exists()
    assert active.of_type("individual").not_ended().exists()
    assert active.of_type("group").ended().exists()
    assert active.of_type("group").not_ended().exists()
    # Cancelled, kept with their attendees, from both supervisors.
    cancelled = sessions.filter(status=TrainingSession.Status.CANCELLED)
    assert cancelled.count() == 2
    assert all(s.cancelled_at and s.attendee_count for s in cancelled)
    assert cancelled.values("supervisor").distinct().count() == 2
    # A busy day: three or more active sessions on one day.
    per_day = Counter(timezone.localtime(s.start).date() for s in active)
    assert max(per_day.values()) >= 3
    # Back to back.
    ends = {(s.supervisor_id, s.end) for s in active}
    assert any((s.supervisor_id, s.start) in ends for s in active)
    # Mixed recorded attendance, and past sessions still Pending.
    past = SessionAttendee.objects.filter(session__in=active.ended()).values_list(
        "attendance", flat=True
    )
    assert {A.ATTENDED, A.ABSENT, A.EXCUSED, A.PENDING} <= set(past)
    assert active.ended().filter(attendees__attendance=A.PENDING).exists()
    # Linked courses and meeting links.
    assert sessions.filter(course__isnull=False).exists()
    assert sessions.filter(location__startswith="https://").exists()
    # Every record is valid; every attendee is on the owner's team.
    for session in sessions:
        session.full_clean()
        for attendee in session.attendees.select_related("employee__profile"):
            attendee.full_clean()
            assert attendee.employee.profile.supervisor_id == session.supervisor_id
    # Future sessions have no recorded attendance.
    future = SessionAttendee.objects.filter(session__in=sessions.not_ended())
    assert set(future.values_list("attendance", flat=True)) == {A.PENDING}


@pytest.mark.django_db
def test_seed_twice_adds_nothing_and_keeps_changes():
    run_seed()
    changed = TrainingSession.objects.get(title="Ticket triage drill")
    TrainingSession.objects.filter(pk=changed.pk).update(notes="Edited by hand.")
    changed.attendees.update(attendance=A.EXCUSED)
    sessions = list(TrainingSession.objects.order_by("pk").values())
    attendees = list(SessionAttendee.objects.order_by("pk").values())

    out, _ = run_seed()

    assert "Uptraining sessions: 0 created, 12 already present" in out
    assert list(TrainingSession.objects.order_by("pk").values()) == sessions
    assert list(SessionAttendee.objects.order_by("pk").values()) == attendees


@pytest.mark.django_db
def test_seed_reports_a_conflict_instead_of_double_booking():
    """Hand-made data that blocks a demo session is never changed."""
    run_seed()
    blocked = TrainingSession.objects.get(title="Remote headset setup")
    start, end = blocked.start, blocked.end
    attendee = blocked.attendees.get().employee
    SessionAttendee.objects.filter(session=blocked).delete()
    TrainingSession.objects.filter(pk=blocked.pk).update(title="Hand-made session")
    SessionAttendee.objects.create(session=blocked, employee=attendee)

    out, err = run_seed()

    assert "Uptraining sessions: 0 created, 11 already present" in out
    assert "Conflict: session 'Remote headset setup'" in err
    assert not TrainingSession.objects.filter(title="Remote headset setup").exists()
    blocked.refresh_from_db()
    assert (blocked.title, blocked.start, blocked.end) == (
        "Hand-made session",
        start,
        end,
    )
