# TeamTrack

A Django web app where supervisors manage their own team's coaching, training,
development goals and uptraining sessions, and employees see and act on their
own records. Requirements are in `prd/teamtrack.md`, and the phase plan is in
`plans/teamtrack.md`.

**Status:** Phases 1–6 complete: sign-in and profiles; onboarding, passwords,
the employee directory and profile pages; the coaching workflow; the training
catalog with protected course materials; training assignments; and development
goals with progress updates.

## Requirements

- Python 3.14 and [uv](https://docs.astral.sh/uv/)
- No Node or npm. Tailwind CSS and daisyUI are compiled by a standalone program
  that `django-tailwind-cli` downloads on first use (about 110 MB, into
  `.django_tailwind_cli/`, which git ignores).

## Setup

```sh
uv sync                                           # install dependencies
uv run python manage.py migrate                   # create or update the SQLite database
uv run python manage.py tailwind build            # compile assets/css/tailwind.css
uv run python manage.py seed                      # load the fictional demo accounts
uv run python manage.py createsuperuser           # optional: an administrator for /admin/
```

Run the development server and the Tailwind watcher together:

```sh
uv run python manage.py tailwind runserver
```

Then open <http://127.0.0.1:8000/>.

## Demo accounts

All demo data is fictional. Every demo account uses the password
**`TeamTrackDemo1!`**.

| Username     | Name             | Role       | Supervisor       |
|--------------|------------------|------------|------------------|
| `mreyes`     | Morgan Reyes     | Supervisor | —                |
| `pnatarajan` | Priya Natarajan  | Supervisor | —                |
| `jellis`     | Jordan Ellis     | Employee   | Morgan Reyes     |
| `cbrooks`    | Casey Brooks     | Employee   | Morgan Reyes     |
| `tnguyen`    | Taylor Nguyen    | Employee   | Morgan Reyes     |
| `rokafor`    | Riley Okafor     | Employee   | Priya Natarajan  |
| `alindqvist` | Avery Lindqvist  | Employee   | Priya Natarajan  |
| `sdelgado`   | Sam Delgado      | Employee   | Priya Natarajan  |

Morgan Reyes's team also has 24 more fictional employees (`bkim` through
`zokoro`, employee IDs TT-2004 to TT-2027) across Customer Support, Technical
Support, Quality Assurance and Training. That's 27 people, so the 25-per-page
employee directory has a second page.

`seed` also adds 10 fictional coaching records across both teams, covering all
four types and every state: drafts, shared records awaiting acknowledgment,
acknowledged records with and without a comment, a record with an addendum, a
follow-up that is due, and a completed follow-up. Their dates are set relative
to the day they're first created.

`seed` also adds 6 fictional training courses, 3 from each supervisor:

| Course                      | Creator         | External link | Material file                   |
|-----------------------------|-----------------|---------------|---------------------------------|
| De-escalation Basics        | Morgan Reyes    | Yes           | `de-escalation-checklist.txt`   |
| Writing Clear Ticket Notes  | Morgan Reyes    | —             | `ticket-notes-guide.pdf`        |
| Knowledge Base Style Guide  | Morgan Reyes    | Yes           | —                               |
| Forklift Safety Refresher   | Priya Natarajan | —             | `forklift-safety-refresher.pdf` |
| Cycle Counting Fundamentals | Priya Natarajan | Yes           | —                               |
| Work Order Documentation    | Priya Natarajan | —             | —                               |

The links point to `example.com`, and the material files are small fictional
documents.

`seed` also adds 13 fictional training assignments across both teams, each
assigned by the employee's supervisor. Due dates are relative to the day the
assignment is first created, so "−4 days" means overdue by four days:

| Employee        | Course                      | Due       | Seeded state                 |
|-----------------|-----------------------------|-----------|------------------------------|
| Jordan Ellis    | De-escalation Basics        | +10 days  | Open                         |
| Jordan Ellis    | Writing Clear Ticket Notes  | −4 days   | Open (overdue)               |
| Casey Brooks    | De-escalation Basics        | +5 days   | Completed, with a note       |
| Casey Brooks    | Knowledge Base Style Guide  | +6 days   | Completed, then reopened     |
| Taylor Nguyen   | Knowledge Base Style Guide  | −10 days  | Open (overdue)               |
| Taylor Nguyen   | Writing Clear Ticket Notes  | +3 days   | Open (due this week)         |
| Blake Kim       | De-escalation Basics        | +20 days  | Open                         |
| Riley Okafor    | Forklift Safety Refresher   | −6 days   | Open (overdue)               |
| Riley Okafor    | Work Order Documentation    | +2 days   | Completed, no note           |
| Avery Lindqvist | Cycle Counting Fundamentals | +7 days   | Open                         |
| Avery Lindqvist | Forklift Safety Refresher   | −3 days   | Completed, then reopened (overdue) |
| Sam Delgado     | Work Order Documentation    | +2 days   | Open                         |
| Sam Delgado     | De-escalation Basics        | +14 days  | Open (a course from Morgan Reyes's catalog, since the catalog is shared) |

Assignments are matched by employee and course: if the employee already has
any assignment of that course, the demo one is left alone, so a second run
never completes or reopens anything.

`seed` also adds 12 fictional development goals across both teams, each created
by the employee's supervisor. Target dates are relative to the day the goal is
first created:

| Employee        | Goal                            | Target    | Seeded state              | Latest percent |
|-----------------|---------------------------------|-----------|---------------------------|----------------|
| Jordan Ellis    | Shorten call wrap-up time       | +30 days  | Active                    | 45% (then a text-only update) |
| Jordan Ellis    | Lead a weekly team huddle       | −5 days   | Active (overdue)          | 60% (then a text-only update) |
| Casey Brooks    | Mentor a new support specialist | +10 days  | Completed                 | 100%           |
| Casey Brooks    | Learn basic reporting queries   | +6 days   | Active, no updates        | None           |
| Taylor Nguyen   | Refresh ten help articles       | +45 days  | Active                    | 35% (lowered from 60%) |
| Taylor Nguyen   | Redesign the article template   | +20 days  | Cancelled                 | 10%            |
| Blake Kim       | Handle escalations independently | +60 days | Active                    | 0%             |
| Riley Okafor    | Cut dock turnaround delays      | −8 days   | Active (overdue)          | 40%            |
| Riley Okafor    | Run a dock safety walkthrough   | +4 days   | Completed                 | 100%           |
| Avery Lindqvist | Reduce cycle count differences  | +21 days  | Active                    | 25% (then a text-only update) |
| Avery Lindqvist | Document the receiving process  | +14 days  | Completed, then reopened  | 90%            |
| Sam Delgado     | Plan the maintenance calendar   | +25 days  | Cancelled, no updates     | None           |

Goals are matched by employee and title. An existing goal is left alone, so a
second run never adds updates or changes a status.

`seed` is safe to run again. It creates only missing demo data and never
changes, resets or deletes existing rows, including demo accounts you've
edited. If a demo username or employee ID is already used by a different
account, that account is left alone, the conflict is printed as a warning, and
the summary line counts it as skipped.

## Training catalog and protected materials

- The course catalog at `/training/courses/` is shared. Every signed-in user
  with a TeamTrack profile can browse it and download course materials.
  Supervisors add courses. Only the supervisor who created a course can edit
  or delete it, and a course that has training assignments can't be deleted.
- Material files are stored in `protected_media/` (git-ignored, created on the
  first upload), outside any public media or static folder. No URL serves
  that folder. Files are downloaded only through
  `/training/courses/<id>/material/`, which requires sign-in and a valid
  profile and always sends the file as an attachment, with
  `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.
- Uploads are limited to PDF, Word (`.doc`, `.docx`), PowerPoint (`.ppt`,
  `.pptx`), Excel (`.xls`, `.xlsx`), plain text (`.txt`), PNG and JPEG
  (`.jpg`, `.jpeg`) files of at most 10 MB. HTML, SVG and every other type are
  rejected.
- Each upload is stored under its own unique folder with its original file
  name. A replaced or removed material file, and the file of a deleted course,
  is deleted only after the database change is saved.
- Tests store uploads in a temporary folder, never in `protected_media/`.

## Training assignments

- Supervisors assign a course to several of their own active employees at
  once at `/training/assign/`, with a required due date of today or later.
  Anyone who already has an active (incomplete) assignment of the course is
  skipped, and the confirmation names who was assigned and who was skipped.
  If any chosen employee isn't an active member of the supervisor's team, the
  whole request is refused and nothing is assigned.
- A database rule allows only one active assignment of a course per employee.
  Completing an assignment frees the course to be assigned again.
- Only the assigned employee can mark an assignment complete, with an optional
  note. The completion time and note can't be changed afterwards.
- Only the employee's current supervisor can reopen a completed assignment.
  Reopening clears the completion time and note and keeps everything else.
  A reopen that would make a second active assignment is refused with a
  message.
- "Overdue" means open with a due date before today (Central time). It is
  calculated, never stored, and labeled with text as well as colour.
- Access: an assignment outside your scope (another supervisor's team, or
  another employee's assignment) returns 404. A forbidden action in scope
  returns 403: an employee assigning or reopening, a supervisor completing,
  completing twice, or reopening an open assignment. Reopen and complete
  change data only through POST.
- Navigation: "Training catalog" opens the shared catalog. "Assignments"
  (supervisors) or "My training" (employees) opens the assignment list.
  Supervisors can also assign from a course's page (Assign) and from an
  employee's Training tab (Assign training), which preselect the course or
  employee.
- `/training/assignments/` lists assignments in your scope, filtered by query
  parameters: `status=open` (default), `overdue`, `completed` or `all`;
  `employee=<id>`; `course=<id>`; and `inactive=1` to include deactivated
  employees. The employee profile's Training tab shows the same scoped list.

## Development goals

- Supervisors create goals for their own active employees at `/goals/new/`, with
  a title, description, optional success criteria and a target date of today or
  later. There are no drafts: the employee sees a goal right away. Goals can't
  be edited or deleted. To fix a mistake, cancel the goal and create a new one.
- While a goal is Active, the employee and their current supervisor post
  progress updates with a note, a whole percent from 0 to 100, or both. Updates
  keep their author and time and can't be edited or deleted.
- A goal's latest percent comes from the newest update that has one, even if
  it's lower than an earlier one or zero. Text-only updates don't change it. It
  is calculated, never stored. Reporting 100% doesn't complete the goal.
- Only the employee's current supervisor can complete, cancel or reopen a goal.
  An Active goal can become Completed or Cancelled, and either can be reopened
  to Active. Any other change is refused. Completed and cancelled goals are
  read-only until reopened. Reopening keeps the target date and the progress
  history, so the goal may be overdue again.
- "Overdue" means Active with a target date before today (Central time). It is
  calculated, never stored.
- After a transfer, the new supervisor manages the goal. Its creator and
  progress history don't change.
- Access: a goal outside your scope returns 404. A forbidden action in scope
  returns 403: an employee creating a goal or changing its status, posting to a
  closed goal, or an invalid status change. The status actions are POST only, so
  opening one of their URLs directly returns 405.
- `/goals/` lists goals in your scope, filtered by query parameters:
  `status=active` (default), `overdue`, `completed`, `cancelled` or `all`;
  `employee=<id>`; and `inactive=1` to include deactivated employees. The
  employee profile's Goals tab shows the same scoped goals.

- Navigation: "Goals" (supervisors) or "My goals" (employees) opens the goal
  list. "New goal" on an employee's Goals tab preselects that employee.

## Known limitations and deferred work

- The navigation menu wraps to a second line on windows about 1280 px wide, and
  to a third at about 1024 px. It stays usable. The cleanup is reserved for
  Phase 10.
- Uptraining sessions (Phase 7), the deactivation and transfer workflows
  (Phase 8), the calendar (Phase 9) and the real dashboards (Phase 10) aren't
  built yet. An administrator can already change an employee's supervisor in
  admin, and access to the employee's records moves right away.
- Django's system check prints the `django_tailwind_cli.W002` deprecation
  warning on every `manage.py` command. See the setup compatibility checks below.

Administrators sign in to `/admin/` with a superuser. A superuser without a
TeamTrack profile can use admin but gets an "Access denied" page in the app.

## Quality checks

Every phase must pass all four before it's committed:

```sh
uv run pytest                    # full test suite
uv run ruff format --check .     # formatting
uv run ruff check .              # linting
```

plus manual verification in the browser.

## Setup compatibility checks (Phase 1)

These are the open questions from `research/technical-research.md` section 6,
checked on 2026-12-10 (Windows 11, Python 3.14.7, Django 6.1.4).

1. **Standalone program pin:** `django-tailwind-cli` 4.10.1 downloads and runs
   `TAILWIND_CLI_VERSION = "2.10.35"` (tailwind-cli-extra) on Windows. It builds
   with Tailwind 4.3.4 and daisyUI 5.7.50. The 2.9.2 fallback wasn't needed.
2. **daisyUI classes and theme:** every class the calendar prototypes rely on
   (`tabs-box`, `badge-soft`, `alert-soft`, `fieldset`, `fieldset-legend`,
   `menu-active`, `join`, `toast`) compiles with daisyUI 5.7.50, and the
   `corporate` theme is in the compiled CSS and applied via
   `data-theme="corporate"`.
3. **Deprecation of the bundled daisyUI program:** the 4.10.0 changelog says
   tailwind-cli-extra "is deprecated as the daisyUI source. It stays the
   default for now." The settings docs say it "will be removed", but no removal
   version or date is given, and there's no release after 4.10.1. TeamTrack
   keeps the approved bundled program. Django's system check prints warning
   `django_tailwind_cli.W002` about this on every command. The migration path,
   if removal is announced, is `TAILWIND_CLI_DAISY_UI_SOURCE = "plugin"`.
4. **Compiled CSS location:** the default output is `css/tailwind.css` under the
   first `STATICFILES_DIRS` entry, so `assets/css/tailwind.css` (git-ignored).
   The source CSS lives at `tailwind/source.css`, outside `assets/`, because
   4.10.1 warns (W001) when the source is inside a static files directory.
5. **htmx:** pinned to **2.0.11** (npm `latest` for htmx 2, released
   2026-09-22) at `assets/js/htmx.min.js`. It supports
   `historyRestoreAsHxRequest`, which `templates/base.html` sets to `false`.
6. **Packaging stub:** removed (`src/teamtrack`, the `uv_build` build system and
   the script entry point). TeamTrack is a plain Django project, like
   ThoughtTronix.

Also found during setup: Ruff 0.17 formats Python code blocks in Markdown and
enables more rules by default than the Ruff 0.15 used in ThoughtTronix.
`pyproject.toml` therefore excludes Markdown files and pins the classic default
rules (`E4`, `E7`, `E9`, `F`) before adding `I`, `DJ`, `UP` and `B`.
