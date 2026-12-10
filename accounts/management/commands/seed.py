"""Load fictional demo data. Safe to run repeatedly.

Every record is validated with full_clean() before it is saved. The command
never flushes, resets or deletes anything, and has no reset option.
"""

from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Profile

User = get_user_model()

# Shared password for every demo account (fictional data only).
DEMO_PASSWORD = "TeamTrackDemo1!"

SUPERVISORS = [
    {
        "username": "mreyes",
        "first_name": "Morgan",
        "last_name": "Reyes",
        "employee_id": "TT-1001",
        "job_title": "Support Team Supervisor",
        "department": "Customer Support",
        "hire_date": date(2019, 3, 4),
    },
    {
        "username": "pnatarajan",
        "first_name": "Priya",
        "last_name": "Natarajan",
        "employee_id": "TT-1002",
        "job_title": "Operations Supervisor",
        "department": "Operations",
        "hire_date": date(2020, 8, 17),
    },
]

EMPLOYEES = [
    # Morgan Reyes's team
    {
        "username": "jellis",
        "first_name": "Jordan",
        "last_name": "Ellis",
        "employee_id": "TT-2001",
        "job_title": "Support Specialist",
        "department": "Customer Support",
        "hire_date": date(2023, 1, 9),
        "supervisor": "mreyes",
    },
    {
        "username": "cbrooks",
        "first_name": "Casey",
        "last_name": "Brooks",
        "employee_id": "TT-2002",
        "job_title": "Senior Support Specialist",
        "department": "Customer Support",
        "hire_date": date(2021, 6, 14),
        "supervisor": "mreyes",
    },
    {
        "username": "tnguyen",
        "first_name": "Taylor",
        "last_name": "Nguyen",
        "employee_id": "TT-2003",
        "job_title": "Knowledge Base Editor",
        "department": "Customer Support",
        "hire_date": date(2024, 2, 26),
        "supervisor": "mreyes",
    },
    # Priya Natarajan's team
    {
        "username": "rokafor",
        "first_name": "Riley",
        "last_name": "Okafor",
        "employee_id": "TT-3001",
        "job_title": "Logistics Coordinator",
        "department": "Operations",
        "hire_date": date(2022, 9, 6),
        "supervisor": "pnatarajan",
    },
    {
        "username": "alindqvist",
        "first_name": "Avery",
        "last_name": "Lindqvist",
        "employee_id": "TT-3002",
        "job_title": "Inventory Analyst",
        "department": "Operations",
        "hire_date": date(2023, 11, 13),
        "supervisor": "pnatarajan",
    },
    {
        "username": "sdelgado",
        "first_name": "Sam",
        "last_name": "Delgado",
        "employee_id": "TT-3003",
        "job_title": "Facilities Technician",
        "department": "Facilities",
        "hire_date": date(2025, 4, 21),
        "supervisor": "pnatarajan",
    },
]


class Command(BaseCommand):
    help = "Load fictional TeamTrack demo data. Safe to run more than once."

    def handle(self, *args, **options):
        self.created = 0
        self.present = 0
        self.conflicts = []
        # Usernames whose demo account exists (or was just created) and can
        # be used as a supervisor. Conflicting accounts are never added.
        self.usable_supervisors = set()

        with transaction.atomic():
            for spec in SUPERVISORS:
                if self._seed_person(spec, Profile.Role.SUPERVISOR):
                    self.usable_supervisors.add(spec["username"])
            for spec in EMPLOYEES:
                self._seed_person(spec, Profile.Role.EMPLOYEE)

        for message in self.conflicts:
            self.stderr.write(self.style.WARNING(f"Conflict: {message}"))
        summary = (
            f"Demo accounts: {self.created} created, {self.present} already "
            f"present (left unchanged), {len(self.conflicts)} skipped due to "
            "conflicts."
        )
        style = self.style.WARNING if self.conflicts else self.style.SUCCESS
        self.stdout.write(style(summary))

    def _seed_person(self, spec, role):
        """Create one demo account if it's missing. Never modify existing rows.

        Returns True when the demo account exists afterwards (created now or
        already present), False when it was skipped because of a conflict.
        """
        username = spec["username"]
        employee_id = spec["employee_id"]
        user = User.objects.filter(username=username).first()

        if user is not None:
            profile = Profile.objects.filter(user=user).first()
            if profile is None:
                return self._conflict(
                    f"username '{username}' belongs to an existing account "
                    "with no profile. It was not changed."
                )
            if profile.employee_id != employee_id:
                return self._conflict(
                    f"username '{username}' belongs to an existing account "
                    f"with employee ID '{profile.employee_id}', not the demo "
                    f"ID '{employee_id}'. It was not changed."
                )
            self.present += 1
            return True

        if Profile.objects.filter(employee_id=employee_id).exists():
            return self._conflict(
                f"employee ID '{employee_id}' is already used by another "
                f"account, so demo account '{username}' was not created."
            )

        supervisor = None
        supervisor_username = spec.get("supervisor")
        if supervisor_username:
            if supervisor_username not in self.usable_supervisors:
                return self._conflict(
                    f"demo account '{username}' was not created because its "
                    f"supervisor '{supervisor_username}' was skipped."
                )
            supervisor = User.objects.get(username=supervisor_username)

        user = User(
            username=username,
            first_name=spec["first_name"],
            last_name=spec["last_name"],
            email=f"{username}@example.com",
        )
        user.set_password(DEMO_PASSWORD)
        profile = Profile(
            user=user,
            role=role,
            supervisor=supervisor,
            employee_id=employee_id,
            job_title=spec["job_title"],
            department=spec["department"],
            hire_date=spec["hire_date"],
        )
        try:
            user.full_clean()
            # The user has no pk yet; validate everything except that link.
            profile.full_clean(exclude=["user"])
        except ValidationError as error:
            return self._conflict(
                f"demo account '{username}' failed validation: "
                f"{'; '.join(error.messages)}"
            )
        user.save()
        profile.user = user
        profile.full_clean()
        profile.save()
        self.created += 1
        return True

    def _conflict(self, message):
        self.conflicts.append(message)
        return False
