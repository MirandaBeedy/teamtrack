# TeamTrack

A Django web app where supervisors manage their own team's coaching, training,
development goals and uptraining sessions, and employees see and act on their
own records. Requirements are in `prd/teamtrack.md`, and the phase plan is in
`plans/teamtrack.md`.

**Status:** Phases 1–10 complete: sign-in and profiles; onboarding, passwords,
the employee directory and profile pages; the coaching workflow; the training
catalog with protected course materials; training assignments; development
goals with progress updates; uptraining sessions with attendance;
deactivation, transfers and reactivation; the Agenda and Month calendar; and
the supervisor and employee dashboards with responsive navigation.

## Project artifacts

Where each project deliverable lives in this repository:

| Artifact | Location |
|---|---|
| Django application | `accounts/`, `coaching/`, `training/`, `goals/`, `scheduling/`, `dashboard/`, project settings in `config/`, templates in `templates/` |
| Migrations | `<app>/migrations/` (the `dashboard` app has no models, so no migrations) |
| Dependencies | `pyproject.toml` and `uv.lock` (Python version in `.python-version`) |
| Automated tests | `<app>/tests/test_*.py`, shared fixtures in `conftest.py`. See "Test coverage" below for how they map to the PRD. |
| Research findings | `research/technical-research.md`: questions, sources, findings and the decisions they support, including Revision 1 (the stack correction) |
| Prototypes | `prototypes/calendar.html` and `prototypes/calendar-variants.html` (throwaway, reference only, never used in production code) |
| Prototype decision | `prototypes/calendar-decisions.md`: the design question and the chosen Agenda and Month calendar |
| Product requirements (PRD) | `prd/teamtrack.md`, including its "Scope changes" section |
| Phased implementation plan | `plans/teamtrack.md` (10 phases with acceptance criteria and user story coverage) |
| Project instructions for Claude Code | `CLAUDE.md` |
| AI session log | `PROMPTS.md`: every prompt, newest first, with each phase's TDD evidence, decisions, browser verification results and what went sideways |
| Project Claude Code skills | `.claude/skills/` (`grill-me`, `research`, `prototype`, `to-prd`, `prd-to-plan`, `implement`, `tdd`, `handoff`) |
| Verification and review notes | the "Browser verification" and "What went sideways" parts of each phase entry in `PROMPTS.md`; "Known limitations and deferred work", "Test coverage", "Quality checks" and "Setup compatibility checks" in this README |
| Reflection | `REFLECTION.md` (complete; written by the project owner) |
| Phase commits | one commit per phase on `main`, "Implement Phase 1: …" through "Implement Phase 10: …" |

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

### A fresh demo database

`seed` only adds missing demo data and never changes or deletes rows, so the
cleanest demonstration starts from a new database. Seeded dates are relative
to the day `seed` first runs, so a fresh database also brings the overdue,
due-soon and upcoming items back in line with today. Keep a copy of the old
database (and of `protected_media/`, which holds uploaded course materials)
before you start:

```sh
# Stop the server first, then move db.sqlite3 (and protected_media/) somewhere safe.
uv run python manage.py migrate
uv run python manage.py seed
uv run python manage.py createsuperuser           # optional: an administrator for /admin/
```

## Configuration

TeamTrack has no environment file. Its settings live in `config/settings.py`
and are set up for **local development**:

| Setting | Value | Notes |
|---|---|---|
| `SECRET_KEY` | Django's generated `django-insecure-…` key, in the file | Development only. A production deployment needs its own secret key, kept out of the repository (for example in an environment variable). |
| `DEBUG` | `True` | Development only. Production must set it to `False`. |
| `ALLOWED_HOSTS` | empty | Fine with `DEBUG = True` on `127.0.0.1`/`localhost`. Production must list its host names. |
| `TIME_ZONE` / `USE_TZ` | `America/Chicago` / `True` | Datetimes are stored timezone-aware and shown in Central time. "Today", overdue and due-soon checks use the Central date. |
| `DUE_SOON_DAYS` | `7` | The "due soon" window: today through today + 6. Used by the dashboards' This Week section and the calendar's 7-day statistics. |
| `DATABASES` | SQLite `db.sqlite3` | `transaction_mode: IMMEDIATE` and a 20-second lock `timeout`, so concurrent writes wait instead of failing. No automatic per-request transactions. |
| `PROTECTED_MEDIA_ROOT` | `protected_media/` | Course materials, served only through the signed-in download view, never as public media. Git ignores it. |
| `LOGIN_URL`, `LOGIN_REDIRECT_URL`, `LOGOUT_REDIRECT_URL` | sign-in page, dashboard, sign-in page | Sign-in lands on the dashboard for your role. |
| `CSRF_FAILURE_VIEW` | `accounts.views.csrf_failure` | Explains a refused form. The request is still refused with 403. |
| `AUTH_PASSWORD_VALIDATORS` | Django's four default validators | Also applied to generated temporary passwords. |
| `MAILERS` | console backend | TeamTrack sends no email; this is Django's default for development. |
| `TAILWIND_CLI_VERSION`, `TAILWIND_CLI_SRC_CSS`, `TAILWIND_CLI_USE_DAISY_UI` | `2.10.35`, `tailwind/source.css`, `True` | The pinned standalone Tailwind and daisyUI program (see "Setup compatibility checks"). |

A few fixed rules live in code rather than settings: a calendar day is busy
with 3 or more active sessions (`BUSY_DAY_THRESHOLD` in
`scheduling/calendar.py`), a Month view cell shows 3 sessions before
"+N more" (`MONTH_CELL_LIMIT`), and lists show 25 items per page.

Production deployment is outside this project's scope. Beyond the settings
above, it would also need HTTPS-related security settings and a production
web server.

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
| `rhale`      | Rowan Hale       | Employee (deactivated) | Priya Natarajan |

Rowan Hale (`rhale`, TT-3004) is created deactivated, so signing in as
`rhale` is refused. The account appears under the employee directory's
Inactive filter for Priya Natarajan, and only an administrator can reactivate
it in Django admin.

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

`seed` also adds 12 fictional uptraining sessions, each owned by the
supervisor of its attendees. Dates are relative to the day the session is first
created (the current demo database was seeded on Saturday, December 12, 2026), and times
are Central:

| Session                      | Owner           | When                   | Attendees                                | Seeded state |
|------------------------------|-----------------|------------------------|------------------------------------------|--------------|
| Call wrap-up refresher       | Morgan Reyes    | −6 days, 9–10 AM       | Jordan Ellis                             | Ended: Attended |
| Escalation handling workshop | Morgan Reyes    | −3 days, 1–2:30 PM     | Jordan Ellis, Casey Brooks, Taylor Nguyen, Blake Kim | Ended: Attended, Absent, Excused, Pending (needs attendance) |
| Knowledge base style review  | Morgan Reyes    | −1 day, 10–11 AM       | Taylor Nguyen                            | Ended: Pending (needs attendance), meeting link |
| Ticket triage drill          | Morgan Reyes    | +2 days, 9–10 AM       | Jordan Ellis, Casey Brooks               | Scheduled (busy day) |
| Quality call review          | Morgan Reyes    | +2 days, 10–11 AM      | Drew Carter                              | Scheduled (busy day, back-to-back with the drill) |
| New tools walkthrough        | Morgan Reyes    | +2 days, 1–2 PM        | Blake Kim, Finley Morales, Harper Sato   | Scheduled (busy day), meeting link |
| Reporting queries coaching   | Morgan Reyes    | +5 days, 10–11 AM      | Casey Brooks                             | Cancelled |
| Remote headset setup         | Morgan Reyes    | +8 days, 3–3:30 PM     | Indigo Whitfield                         | Scheduled, meeting link |
| Dock safety walkthrough      | Priya Natarajan | −4 days, 8–9 AM        | Riley Okafor, Avery Lindqvist, Sam Delgado | Ended: Attended, Attended, Absent |
| Maintenance log review       | Priya Natarajan | +1 day, 2–2:30 PM      | Sam Delgado                              | Scheduled, meeting link |
| Cycle count practice         | Priya Natarajan | +3 days, 9–10 AM       | Avery Lindqvist                          | Scheduled |
| Forklift refresher practical | Priya Natarajan | +6 days, 1–3 PM        | Riley Okafor, Sam Delgado                | Cancelled |

Sessions are matched by owner and title. An existing session is left alone,
so a second run never changes a time, an attendee or an attendance status. A
demo session that would overlap a session you've added yourself is skipped
and reported as a conflict instead of double-booking anyone.

`seed` is safe to run again. It creates only missing demo data and never
changes, resets or deletes existing rows, including demo accounts you've
edited. If a demo username or employee ID is already used by a different
account, that account is left alone, the conflict is printed as a warning, and
the summary line counts it as skipped.

## Training catalog and protected materials

- The course catalog at `/training/courses/` is shared. Every signed-in user
  with a TeamTrack profile can browse it and download course materials.
  Supervisors add courses. Only the supervisor who created a course can edit
  or delete it, and a course that has training assignments or is linked to
  uptraining sessions can't be deleted.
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

## Uptraining sessions

- **Scheduling:** supervisors schedule sessions for their own active employees
  at `/sessions/new/`, with a title, a date, start and end times, a location
  or meeting link, at least one attendee, an optional linked course and
  optional notes. One attendee makes an individual session, more make a group.
  This is calculated, never stored. `?date=YYYY-MM-DD` (today or later) and
  `?employee=<id>` prefill the form, and an employee's Sessions tab has a
  "Schedule session" button.
- **Times:** dates and times are read as Central time (America/Chicago). The
  end must be after the start, and the start must be in the future, checked on
  the server when the session is saved. A time that doesn't exist because the
  clocks spring forward (for example 2:30 AM on March 14, 2027) or happens
  twice because they fall back (1:30 AM on November 7, 2027) is refused with a
  message instead of being guessed.
- **Conflicts:** nobody can be double-booked. A session that starts before
  another active session ends and ends after it starts is refused if it would
  overlap the supervisor's own sessions or any attendee's sessions, including
  sessions booked by another supervisor. Back-to-back sessions are fine, and
  cancelled sessions never conflict. Each conflict gets its own message naming
  the other session and its time, never its location, notes or other attendees.
- **Editing and cancelling:** only the owning supervisor can edit or cancel a
  session, and only before it starts. Editing can change the time and the
  attendees, with the same checks. Cancelling asks for confirmation and keeps
  the session and its attendees in the history, crossed out and labelled
  "Cancelled". A cancelled session can't be edited, cancelled again or have
  attendance recorded.
- **Attendance:** every attendee starts as Pending. From the moment a session
  ends, its owner can record or correct each attendee as Attended, Absent or
  Excused at `/sessions/<id>/attendance/`. Linking a course describes the
  session only and never completes an assignment.
- **Privacy:** the owner sees every attendance status. An employee sees the
  names of the other attendees but only their own status. A supervisor viewing
  a session because one of their current employees attends it (for example
  after a transfer) sees it read-only, with only their own employees' statuses.
  This applies to the list, the detail page and the profile's Sessions tab,
  including badges, counts and the page source.
- **Meeting links:** a location that's a valid `http` or `https` URL becomes a
  link that opens in a new tab. Anything else, such as `javascript:alert(1)`,
  is shown as plain text.
- **Access:** a session outside your scope returns 404. A forbidden action in
  scope returns 403: an employee scheduling or recording attendance, a
  non-owner using a control, editing or cancelling a session that has started
  or is cancelled, or recording attendance before the end. Every change is a
  POST and is checked again on the server inside its transaction.
- `/sessions/` lists sessions in your scope, filtered by query parameters:
  `show=upcoming` (default), `past`, `cancelled`, `needs_attendance`
  (supervisors only: their own ended sessions with a Pending attendee) or
  `all`; `type=individual` or `group`; and `employee=<id>`. It shows 25 per
  page. Ended sessions with a Pending attendee get a "Record attendance" badge
  for their owner. The employee profile's Sessions tab shows that employee's
  sessions.
- Navigation: since Phase 9, "Calendar" (supervisors) or "My calendar"
  (employees) opens the calendar. Its "List view" button opens `/sessions/`,
  which links back with "Calendar view".

## Calendar

- **Two views, one set of rules.** The Agenda (`/calendar/`, the default) and
  the Month view (`/calendar/month/<year>/<month>/`) are switched with tabs.
  Both show the same sessions as `/sessions/`, with the same scoping,
  attendance privacy and actions: supervisors see the sessions they own (plus,
  read-only, sessions their current employees attend), and employees see only
  sessions they attend. The calendar shows uptraining sessions only. Training
  due dates and goal target dates belong on the dashboards (Phase 10). All
  times are Central.
- **Agenda:** the start date plus the following 13 days, grouped by the
  Central day each session starts on. Query parameters:
  - `start=YYYY-MM-DD`: the first day (default today). An unreadable date
    falls back to today.
  - `type=all|individual|group`: which sessions are listed.
  - `cancelled=1`: also list cancelled sessions, crossed out and labelled
    "Cancelled".
  - `month=YYYY-MM`: the month the compact calendar shows (default the start
    date's month).
- **Agenda day headers** show a **Today** badge and a **Busy** badge when the
  day has 3 or more active (non-cancelled) sessions. The threshold is
  `BUSY_DAY_THRESHOLD` in `scheduling/calendar.py`, and the type and
  cancelled filters never change it. Supervisors get a **+ Schedule** link on
  today and later days, which opens `/sessions/new/?date=…`. The form still
  checks the date on the server and leaves a past date blank.
- **Session rows** expand in place (no extra request) to show the type, linked
  course, Central time, location or meeting link, attendees and the actions
  the session detail page allows: Record attendance after the end, and Edit or
  Cancel session before the start, for the owner only. Employees see every
  attendee's name but only their own attendance status.
- **Compact month calendar:** dots show each day's active sessions and a
  yellow bar marks busy days. Selecting a date only moves the Agenda's start;
  it never opens the session form. ‹ and › change the month shown, and
  **Today** returns the Agenda to today.
- **Next 7 days:** active, group, individual and cancelled counts and the
  busiest day, for today through today + 6 (`DUE_SOON_DAYS`). They ignore
  the Agenda's start date and filters.
- **Month view:** a Sunday-first grid with Previous, Today and Next. Each day
  lists up to 3 sessions (time, title and an individual or group icon on a
  matching colour, never colour alone), with cancelled sessions crossed out
  and labelled. "+N more" opens the Agenda starting on that day with
  cancelled sessions shown. Supervisors can click today's or a later day's
  number to open the session form with that date filled in. Clicking a
  session opens its detail page. Employees get no clickable dates.
- **htmx:** navigation, filters and tabs load just the calendar content and
  push the URL into the browser history. Every link is also a normal link, so
  Back, Forward, refresh, bookmarks and browsing without JavaScript all get the
  full page. A calendar view returns the partial only when `HX-Request` is
  present and `HX-History-Restore-Request` is absent
  (`accounts/htmx.py`), and every response has
  `Vary: HX-Request, HX-History-Restore-Request`.

## Deactivation, transfers and reactivation

- **Supervisor deactivation:** a supervisor deactivates one of their own active
  employees from the profile's **Deactivate** button. A confirmation page at
  `/employees/<id>/deactivate/` lists the effects, and only its POST changes
  anything. Another supervisor's employee returns 404, and an employee
  returns 403. Deactivating twice changes nothing more. Supervisors can't
  reactivate anyone.
- **What deactivation does**, in one transaction that rolls back completely if
  any step fails:
  - The account can't sign in.
  - Every browser where the employee is already signed in loses access right
    away. Their sign-in sessions are deleted, so they stay ended even after a
    reactivation. Other people's sessions are untouched, and the password and
    the password-change requirement don't change.
  - The employee is removed from every session that starts strictly after now
    and isn't cancelled. A session that still has other attendees stays
    scheduled, and its individual or group type updates with it. A session
    left with nobody is cancelled, not deleted. Past, in-progress and cancelled
    sessions keep their attendees and attendance.
  - Coaching records, training assignments, goals, progress updates and
    session history are kept. The current supervisor still sees them under the
    directory's **Inactive** filter (`/employees/?status=inactive`).
- **Administrator deactivation:** unticking **Active** in Django admin does the
  same, including ending the employee's sign-ins.
- **Transfers:** changing an employee's supervisor in admin moves access to
  their records to the new supervisor right away. It removes the employee only
  from the previous supervisor's future sessions, with the same rules as
  above. The previous supervisor keeps their past sessions, and the new
  supervisor sees those read-only with only their own employees' attendance.
  A transfer alone doesn't end the employee's sign-ins. A transfer and a
  deactivation saved together do both.
- **Reactivation** is admin-only: tick **Active** again. The employee signs in
  fresh with their existing password. Removed bookings aren't restored and
  cancelled sessions aren't reopened, but the employee can be booked again.
- Edits in admin that change neither the supervisor nor Active touch no
  sessions or sign-ins.

To check this in a browser, sign in as `pnatarajan`, open a team member's
profile and use **Deactivate**. Use a separate browser (not just another
window of the same one) for the employee. A browser keeps one sign-in for the
whole site, so signing in to `/admin/` there replaces the TeamTrack sign-in.

## Dashboards

Signing in opens the dashboard for your role at `/`. Every number links to the
matching filtered list, and the list shows the same number of items, because
both use the same scoping and the same rule. Deactivated employees are left
off both dashboards (their records stay reachable through each list's
"Include inactive employees" filter).

**Supervisor dashboard**

- **Needs Attention:** five counts, each linking to its list:

  | Count                            | Links to                            |
  |----------------------------------|-------------------------------------|
  | Overdue training                 | `/training/assignments/?status=overdue` |
  | Overdue goals                    | `/goals/?status=overdue`            |
  | Coaching awaiting acknowledgment | `/coaching/?status=awaiting`        |
  | Coaching follow-ups due          | `/coaching/?status=follow_up_due`   |
  | Sessions needing attendance      | `/sessions/?show=needs_attendance`  |

  A session needs attendance once it has ended, isn't cancelled, and at least
  one **active** attendee is still Pending. A deactivated attendee's Pending
  status doesn't count (here, on the session list filter or on the "Record
  attendance" badge), but it is kept and can still be recorded from the
  session page.
- **This Week:** sessions, training due dates and goal target dates from
  today through the next six days (`DUE_SOON_DAYS = 7`, Central days).
  Overdue items appear under Needs Attention instead, and cancelled or
  already-ended sessions are left out.
- **Team roster:** each active employee, linked to their profile, with counts
  of open training (`/training/assignments/?employee=<id>`), active goals
  (`/goals/?employee=<id>`) and coaching awaiting acknowledgment
  (`/coaching/?status=awaiting&employee=<id>`).
- **My Drafts:** your own unshared coaching records, newest first, with a link
  to all drafts.

**Employee dashboard**

- Summary counts for coaching to acknowledge, open training, upcoming sessions
  and active goals, linking to `/coaching/?status=awaiting`,
  `/training/assignments/`, `/sessions/` and `/goals/`.
- **Action Needed:** coaching to acknowledge (with an Acknowledge button) and
  open training sorted by due date, with overdue items flagged.
- **Upcoming sessions:** time and location only, never anyone's attendance.
- **Active goals:** target date (overdue ones flagged) and the latest reported
  percent.

The coaching list (`/coaching/`) also accepts `employee=<id>` and
`inactive=1`, like the training and goal lists. An employee outside your scope
matches nothing.

**Navigation:** at 1280 px and wider the links sit in one horizontal menu. On
narrower windows they move into a **Menu** dropdown, and your name opens an
account menu with Change password and Sign out, so the bar never wraps.

## Known limitations and deferred work

- The Month view grid needs at least about 42rem of width, so it scrolls
  sideways on phones. The Agenda view is the phone-friendly calendar.
- Ending an employee's sign-ins reads every unexpired session row in the
  database to find theirs. That's fine at TeamTrack's size. A much larger
  deployment would need a per-user record of sessions.
- Deactivating a supervisor's account doesn't reassign or cancel the sessions
  they own. That's outside the approved scope.
- A session cancelled because cleanup removed its last attendee keeps no
  attendee, so its history doesn't show who was booked.
- **Demo database (Phase 10):** after the demo-readiness review found manual
  test records in the development database (test accounts `jparker` and
  `p8test`, placeholder text such as goal #13's updates, and the Phase 7 and
  Phase 8 browser-test sessions), it was replaced on December 12, 2026 with a
  freshly migrated and seeded database. The previous database and uploaded
  files are kept, verified, in `../teamtrack-db-backups/`
  (`db-before-phase10-demo-20261212-223213.sqlite3` and
  `protected_media-before-phase10-demo-20261212-223213/`, plus the moved
  originals named `...-active-replaced-phase10-...`). The fresh database has no
  administrator until you run `createsuperuser`.
- Django's system check prints the `django_tailwind_cli.W002` deprecation
  warning on every `manage.py` command. See the setup compatibility checks below.

Administrators sign in to `/admin/` with a superuser. A superuser without a
TeamTrack profile can use admin but gets an "Access denied" page in the app.

## Test coverage

Every item in the PRD's required test coverage list has automated tests
(pytest, 675 tests at the end of Phase 10). Where each area is covered:

| PRD coverage item | Tests |
|---|---|
| Another supervisor's employee or record returns 404 | `accounts/tests/test_scoping.py`, `coaching/tests/test_transfer.py`, `goals/tests/test_status.py`, `goals/tests/test_updates.py`, `training/tests/test_assignment_list.py` |
| Employee access to drafts returns 404 | `coaching/tests/test_draft_visibility.py` |
| Forbidden actions within scope return 403 | `coaching/tests/test_lifecycle.py`, `coaching/tests/test_acknowledgment.py`, `coaching/tests/test_addenda_and_follow_up.py`, `accounts/tests/test_temporary_passwords.py`, `accounts/tests/test_deactivation.py` |
| Missing or invalid profile returns 403 | `accounts/tests/test_profile_guard.py`, `scheduling/tests/test_calendar_views.py` |
| Protected downloads (anonymous to login, no profile 403, valid user downloads) | `training/tests/test_material_download.py` |
| Employees never see other attendees' attendance | `scheduling/tests/test_attendance_privacy.py`, `scheduling/tests/test_calendar_views.py`, `dashboard/tests/test_employee_dashboard.py` |
| Coaching lock rules, locked comment, addenda can't change, follow-up completion addendum | `coaching/tests/test_record_lock.py`, `coaching/tests/test_acknowledgment.py`, `coaching/tests/test_addenda_and_follow_up.py` |
| Current supervisor edits and deletes a transferred employee's unacknowledged records; author unchanged | `coaching/tests/test_transfer.py`, `coaching/tests/test_lifecycle.py` |
| Follow-up date before the conversation date rejected | `coaching/tests/test_validation.py` |
| Duplicate active assignment refused (validation and database) | `training/tests/test_assignment_rules.py` |
| Complete then reassign; reopen into a duplicate refused | `training/tests/test_bulk_assign.py`, `training/tests/test_assignment_rules.py`, `training/tests/test_reopen.py` |
| Bulk-assign skip report | `training/tests/test_bulk_assign.py`, `training/tests/test_assign_view.py` |
| Course delete protection; creator-only edits | `training/tests/test_catalog.py`, `training/tests/test_course_permissions.py`, `training/tests/test_assign_view.py` |
| Session overlap, back-to-back allowed, cancelled ignored | `scheduling/tests/test_overlap.py` |
| End after start, no past scheduling, at least one attendee, duplicate attendee | `scheduling/tests/test_create.py`, `scheduling/tests/test_dst.py` |
| Attendance only after the end and never on cancelled sessions | `scheduling/tests/test_attendance.py` |
| Goal updates add-only, percent range, status changes by supervisor only | `goals/tests/test_updates.py`, `goals/tests/test_status.py` |
| Password-change redirect; temporary password stored hashed | `accounts/tests/test_password_change.py`, `accounts/tests/test_temporary_passwords.py` |
| Deactivation blocks login; transfer and deactivation session cleanup, including automatic cancellation | `accounts/tests/test_deactivation.py`, `accounts/tests/test_session_cleanup.py`, `accounts/tests/test_admin_deactivation.py`, `accounts/tests/test_admin_transfer.py` |
| HTMX full page, partial and history restore; both headers in `Vary` | `scheduling/tests/test_calendar_htmx.py`, `scheduling/tests/test_calendar_views.py` |
| Calendar 14-day agenda, seven-day statistics, busy threshold, filters and scoping | `scheduling/tests/test_calendar_agenda.py`, `scheduling/tests/test_calendar_stats.py`, `scheduling/tests/test_calendar_views.py` |
| Dashboards: a session needs attention only while an attendee is Pending; cancelled never | `dashboard/tests/test_needs_attention_sessions.py`, `scheduling/tests/test_needs_attendance_active_only.py` |

Phase 10 also tests that every dashboard count matches its linked list
(`dashboard/tests/test_counts_match_lists.py`), the This Week window
(`test_this_week.py`), the roster, My Drafts and deactivated employees
(`test_supervisor_dashboard.py`), the employee dashboard
(`test_employee_dashboard.py`) and the coaching list filters
(`coaching/tests/test_list_filters.py`).

## Quality checks

Every phase must pass all four before it's committed:

```sh
uv run pytest                    # full test suite
uv run ruff format --check .     # formatting
uv run ruff check .              # linting
```

plus manual verification in the browser. `uv run python manage.py check` and
`uv run python manage.py makemigrations --check --dry-run` should also report
no issues (apart from the `W002` warning described below).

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
