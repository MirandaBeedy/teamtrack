"""A course linked to an uptraining session is protected from deletion."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from conftest import make_course, make_session
from training.models import Course


@pytest.mark.django_db
def test_a_course_linked_to_a_session_cant_be_deleted(client, supervisor, employee):
    course = make_course(supervisor)
    start = timezone.now() + timedelta(days=1)
    session = make_session(
        supervisor, [employee], start, start + timedelta(hours=1), course=course
    )
    client.force_login(supervisor)

    response = client.post(
        reverse("training:course_delete", args=[course.pk]), follow=True
    )

    assert response.status_code == 200
    shown = [str(message) for message in response.context["messages"]]
    assert shown == [
        "This course is linked to uptraining sessions, so it can't be deleted."
    ]
    assert Course.objects.filter(pk=course.pk).exists()
    session.refresh_from_db()
    assert session.course == course
