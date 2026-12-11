"""Fictional development goals for the ``seed`` command.

Each goal is identified by its employee and title. A goal that already
exists is left exactly as it is: no updates are added and its status never
changes. New goals go through the goal services (create, update, complete,
cancel, reopen), so each one is fully validated, and are created by the
employee's current supervisor. Target dates are relative to the day the goal
is first created.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from . import services
from .models import Goal

User = get_user_model()

# Who posts an update: the employee or their supervisor.
E, S = "employee", "supervisor"

# state: "active", "completed", "cancelled" or "reopened" (completed, then
# reopened). updates: (who, text, percent or None), oldest first.
GOALS = [
    # Morgan Reyes's team
    {
        "employee": "jellis",
        "title": "Shorten call wrap-up time",
        "description": "Finish ticket notes and follow-up tasks faster after each "
        "call without losing detail.",
        "success_criteria": "Average wrap-up under four minutes for two weeks.",
        "target_in": 30,
        "state": "active",
        "updates": [
            (E, "Started using the note template on every call.", 20),
            (E, "Average wrap-up is down to five minutes.", 45),
            (S, "The template notes read well. Keep the summaries short.", None),
        ],
    },
    {
        "employee": "jellis",
        "title": "Lead a weekly team huddle",
        "description": "Plan and run the Monday huddle from start to finish.",
        "target_in": -5,
        "state": "active",  # overdue
        "updates": [
            (E, "Ran the first huddle with Casey's help.", 60),
            (S, "Nice start. Let's pick a date for the next one.", None),
        ],
    },
    {
        "employee": "cbrooks",
        "title": "Mentor a new support specialist",
        "description": "Pair with a new specialist for their first month.",
        "success_criteria": "The specialist handles calls alone by week four.",
        "target_in": 10,
        "state": "completed",
        "updates": [
            (E, "Two weeks in. We review calls together every Friday.", 50),
            (E, "The last pairing session is done.", 100),
        ],
    },
    {
        "employee": "cbrooks",
        "title": "Learn basic reporting queries",
        "description": "Build the weekly ticket volume report without help.",
        "target_in": 6,
        "state": "active",
        "updates": [],
    },
    {
        "employee": "tnguyen",
        "title": "Refresh ten help articles",
        "description": "Update the ten most viewed articles that are over a year old.",
        "success_criteria": "Ten articles reviewed, updated and published.",
        "target_in": 45,
        "state": "active",
        "updates": [
            (E, "Six articles are drafted.", 60),
            (E, "Two drafts need a rewrite after review, so I lowered this.", 35),
        ],
    },
    {
        "employee": "tnguyen",
        "title": "Redesign the article template",
        "description": "Propose a new layout for help articles.",
        "target_in": 20,
        "state": "cancelled",
        "updates": [
            (E, "Collected three sample layouts.", 10),
            (S, "The redesign is on hold, so I'm cancelling this goal.", None),
        ],
    },
    {
        "employee": "bkim",
        "title": "Handle escalations independently",
        "description": "Take escalated cases through to resolution.",
        "target_in": 60,
        "state": "active",
        "updates": [(E, "I haven't started yet. My first case is next week.", 0)],
    },
    # Priya Natarajan's team
    {
        "employee": "rokafor",
        "title": "Cut dock turnaround delays",
        "description": "Find the two most common causes of late departures and "
        "fix one of them.",
        "target_in": -8,
        "state": "active",  # overdue
        "updates": [(E, "Logged two weeks of delays by cause.", 40)],
    },
    {
        "employee": "rokafor",
        "title": "Run a dock safety walkthrough",
        "description": "Lead one monthly walkthrough and write up the findings.",
        "target_in": 4,
        "state": "completed",
        "updates": [(E, "Walkthrough done and findings shared.", 100)],
    },
    {
        "employee": "alindqvist",
        "title": "Reduce cycle count differences",
        "description": "Bring the weekly count differences below two percent.",
        "success_criteria": "Under two percent for four weeks in a row.",
        "target_in": 21,
        "state": "active",
        "updates": [
            (E, "Recounted the three worst aisles.", 25),
            (S, "Good progress on aisle seven.", None),
        ],
    },
    {
        "employee": "alindqvist",
        "title": "Document the receiving process",
        "description": "Write a step-by-step guide for receiving deliveries.",
        "target_in": 14,
        "state": "reopened",
        "updates": [(E, "The first version of the guide is finished.", 90)],
    },
    {
        "employee": "sdelgado",
        "title": "Plan the maintenance calendar",
        "description": "Draft a yearly calendar for routine maintenance.",
        "target_in": 25,
        "state": "cancelled",
        "updates": [],
    },
]


def _create(spec, employee, today):
    supervisor = employee.profile.supervisor
    people = {E: employee, S: supervisor}
    goal = services.create_goal(
        supervisor,
        employee,
        title=spec["title"],
        description=spec["description"],
        success_criteria=spec.get("success_criteria", ""),
        target_date=today + timedelta(days=spec["target_in"]),
    )
    for who, text, percent in spec["updates"]:
        services.add_update(goal, people[who], text=text, percent=percent)
    if spec["state"] in ("completed", "reopened"):
        services.complete_goal(goal, supervisor)
    if spec["state"] == "reopened":
        services.reopen_goal(goal, supervisor)
    if spec["state"] == "cancelled":
        services.cancel_goal(goal, supervisor)


def seed_goals(usable_usernames):
    """Create missing demo goals. Returns (created, present, conflicts)."""
    created, present, conflicts = 0, 0, []
    today = timezone.localdate()
    for spec in GOALS:
        label = f"goal '{spec['title']}' for '{spec['employee']}'"
        if spec["employee"] not in usable_usernames:
            conflicts.append(f"{label} was skipped because its account was skipped.")
            continue
        employee = User.objects.select_related("profile").get(username=spec["employee"])
        if Goal.objects.filter(employee=employee, title=spec["title"]).exists():
            present += 1
            continue
        try:
            with transaction.atomic():
                _create(spec, employee, today)
        except (ValidationError, PermissionDenied) as error:
            detail = (
                "; ".join(error.messages)
                if isinstance(error, ValidationError)
                else str(error)
            )
            conflicts.append(f"{label} failed validation: {detail}")
            continue
        created += 1
    return created, present, conflicts
