# TeamTrack

A Django web app where supervisors manage their own team's coaching, training,
development goals and uptraining sessions, and employees see and act on their
own records. Requirements are in `prd/teamtrack.md`, and the phase plan is in
`plans/teamtrack.md`.

**Status:** Phases 1–9 complete: sign-in and profiles; onboarding, passwords,
the employee directory and profile pages; the coaching workflow; the training
catalog with protected course materials; training assignments; development
goals with progress updates; uptraining sessions with attendance;
deactivation, transfers and reactivation; and the Agenda and Month calendar.
Next are the dashboards (Phase 10).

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
created (the table shows a first run on Friday, December 11, 2026), and times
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

## Known limitations and deferred work

- The navigation menu wraps to a second line on windows about 1280 px wide, and
  to a third at about 1024 px. It stays usable. The cleanup is reserved for
  Phase 10.
- The real dashboards (Phase 10) aren't built yet.
- The Month view grid needs at least about 42rem of width and scrolls
  sideways on phones. Responsive layout is part of the Phase 10 navigation
  and layout work.
- Ending an employee's sign-ins reads every unexpired session row in the
  database to find theirs. That's fine at TeamTrack's size. A much larger
  deployment would need a per-user record of sessions.
- Deactivating a supervisor's account doesn't reassign or cancel the sessions
  they own. That's outside the approved scope.
- A session cancelled because cleanup removed its last attendee keeps no
  attendee, so its history doesn't show who was booked.
- In the development database, `seed` reports that it can't book Morgan's
  "Ticket triage drill" demo session. A browser test in Phase 7 renamed it to
  "Ticket triage drill - Updated", so the seed no longer finds it and the time
  is taken. The record is kept as it is.
- The Phase 10 demo-readiness review will list manually created test records
  in the development database (such as goal #13's placeholder updates, the
  Phase 7 browser-test records, including session 15, an additional
  valid-time record found during reconciliation, and the Phase 8 test employee
  `p8test` with sessions 18–23) and change or remove them only with approval.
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
