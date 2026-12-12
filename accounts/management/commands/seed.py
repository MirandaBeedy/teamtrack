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
from coaching.demo import seed_coaching
from goals.demo import seed_goals
from scheduling.demo import seed_sessions
from training.demo import seed_assignments, seed_courses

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
    # Phase 8: a former team member, created deactivated. Shows the
    # directory's Inactive filter; only an administrator can reactivate.
    {
        "username": "rhale",
        "first_name": "Rowan",
        "last_name": "Hale",
        "employee_id": "TT-3004",
        "job_title": "Shipping Clerk",
        "department": "Operations",
        "hire_date": date(2021, 7, 12),
        "supervisor": "pnatarajan",
        "is_active": False,
    },
]

# Phase 2: enough extra people on Morgan Reyes's team (27 in all) to page the
# 25-per-page directory, across several departments. Employee IDs continue
# from TT-2004. Fields: username, first name, last name, job title,
# department, hire date.
# fmt: off
_MORE_REYES_TEAM = [
    ("bkim", "Blake", "Kim", "Support Specialist", "Customer Support", date(2022, 3, 14)),
    ("dcarter", "Drew", "Carter", "Technical Support Analyst", "Technical Support", date(2021, 10, 4)),
    ("eschmidt", "Emerson", "Schmidt", "Quality Analyst", "Quality Assurance", date(2023, 5, 22)),
    ("fmorales", "Finley", "Morales", "Support Specialist", "Customer Support", date(2024, 7, 8)),
    ("gpatel", "Gray", "Patel", "Training Coordinator", "Training", date(2020, 11, 16)),
    ("hsato", "Harper", "Sato", "Technical Support Analyst", "Technical Support", date(2023, 2, 13)),
    ("iwhitfield", "Indigo", "Whitfield", "Support Specialist", "Customer Support", date(2025, 1, 6)),
    ("jmensah", "Jamie", "Mensah", "Escalations Specialist", "Customer Support", date(2021, 8, 23)),
    ("kfarouk", "Kendall", "Farouk", "Quality Analyst", "Quality Assurance", date(2022, 6, 27)),
    ("lbianchi", "Logan", "Bianchi", "Technical Support Analyst", "Technical Support", date(2024, 9, 30)),
    ("mosei", "Marley", "Osei", "Support Specialist", "Customer Support", date(2023, 8, 14)),
    ("nkowalski", "Noel", "Kowalski", "Training Coordinator", "Training", date(2022, 1, 10)),
    ("oramos", "Oakley", "Ramos", "Support Specialist", "Customer Support", date(2025, 3, 17)),
    ("pduarte", "Parker", "Duarte", "Escalations Specialist", "Customer Support", date(2020, 5, 11)),
    ("qadeyemi", "Quincy", "Adeyemi", "Technical Support Analyst", "Technical Support", date(2021, 12, 6)),
    ("rvoss", "Reese", "Voss", "Quality Analyst", "Quality Assurance", date(2024, 4, 15)),
    ("sfitzgerald", "Sage", "Fitzgerald", "Support Specialist", "Customer Support", date(2022, 10, 24)),
    ("tyamada", "Tatum", "Yamada", "Knowledge Base Editor", "Customer Support", date(2023, 11, 27)),
    ("umarsh", "Umi", "Marsh", "Technical Support Analyst", "Technical Support", date(2025, 6, 2)),
    ("vnovak", "Val", "Novak", "Support Specialist", "Customer Support", date(2021, 4, 19)),
    ("wabara", "Wren", "Abara", "Training Coordinator", "Training", date(2024, 1, 22)),
    ("xlindgren", "Xen", "Lindgren", "Support Specialist", "Customer Support", date(2023, 3, 6)),
    ("ysantos", "Yael", "Santos", "Quality Analyst", "Quality Assurance", date(2022, 8, 15)),
    ("zokoro", "Zion", "Okoro", "Technical Support Analyst", "Technical Support", date(2025, 8, 11)),
]
# fmt: on
EMPLOYEES += [
    {
        "username": username,
        "first_name": first_name,
        "last_name": last_name,
        "employee_id": f"TT-{2004 + index}",
        "job_title": job_title,
        "department": department,
        "hire_date": hire_date,
        "supervisor": "mreyes",
    }
    for index, (
        username,
        first_name,
        last_name,
        job_title,
        department,
        hire_date,
    ) in enumerate(_MORE_REYES_TEAM)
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
        usable_accounts = set()

        with transaction.atomic():
            for spec in SUPERVISORS:
                if self._seed_person(spec, Profile.Role.SUPERVISOR):
                    self.usable_supervisors.add(spec["username"])
                    usable_accounts.add(spec["username"])
            for spec in EMPLOYEES:
                if self._seed_person(spec, Profile.Role.EMPLOYEE):
                    usable_accounts.add(spec["username"])
            coaching = seed_coaching(usable_accounts)
            courses = seed_courses(self.usable_supervisors)
            assignments = seed_assignments(usable_accounts)
            goals = seed_goals(usable_accounts)
            sessions = seed_sessions(usable_accounts)

        for message in self.conflicts:
            self.stderr.write(self.style.WARNING(f"Conflict: {message}"))
        summary = (
            f"Demo accounts: {self.created} created, {self.present} already "
            f"present (left unchanged), {len(self.conflicts)} skipped due to "
            "conflicts."
        )
        style = self.style.WARNING if self.conflicts else self.style.SUCCESS
        self.stdout.write(style(summary))
        self._report("Coaching records", *coaching)
        self._report("Training courses", *courses)
        self._report("Training assignments", *assignments)
        self._report("Development goals", *goals)
        self._report("Uptraining sessions", *sessions)

    def _report(self, name, created, present, conflicts):
        for message in conflicts:
            self.stderr.write(self.style.WARNING(f"Conflict: {message}"))
        style = self.style.WARNING if conflicts else self.style.SUCCESS
        self.stdout.write(
            style(
                f"{name}: {created} created, {present} already present (left "
                f"unchanged), {len(conflicts)} skipped due to conflicts."
            )
        )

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
            is_active=spec.get("is_active", True),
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
