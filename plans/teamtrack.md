# Plan: TeamTrack

> Source PRD: `prd/teamtrack.md` (approved 2026-12-10)
> **Status:** Approved (2026-12-10). 10 phases.

All 102 PRD user stories and every approved PRD requirement are kept. Combining phases removed no functionality, validation, authorization or testing requirement. The PRD is the authority for detailed field lists and rules. This plan says which phase delivers each one.

## Architectural decisions

Durable decisions that apply across all phases:

- **Platform:** Django 6.1 (`>=6.1,<6.2`), Python 3.14, uv, SQLite with IMMEDIATE transaction mode and a lock timeout of about 20 seconds, no automatic transaction per request, time zone `America/Chicago` with time-zone-aware datetimes.
- **Front end:** `django-tailwind-cli` 4.10.1 with a pinned standalone program (Tailwind and daisyUI, corporate theme), and no Node or npm. htmx 2.0.x stored locally in static files, with no CDN and no `django-htmx`. Compiled CSS and the downloaded program are not committed.
- **Quality:** pytest with pytest-django, and Ruff (line length 88, migrations excluded, rule sets I, DJ, UP and B).
- **Owning apps:** `accounts`, `coaching`, `training`, `goals`, `scheduling` and `dashboard`, all under the project root next to `config/`.
- **Models and relationships:**
  - `accounts.Profile`: one-to-one with `User`. `role` is supervisor or employee. `supervisor` is a foreign key to `User`, limited to supervisors, `on_delete=PROTECT`, and null for supervisors. Also `employee_id` (unique), `job_title`, `department`, `hire_date` and `must_change_password`.
  - `coaching.CoachingRecord`: foreign keys `employee` and `author` (to `User`) and `follow_up_completed_by` (to `User`, nullable). Also the record type, dates, text fields, `status` (draft or shared), `acknowledged_at`, `employee_comment` and `follow_up_completed_at`.
  - `coaching.CoachingAddendum`: foreign key to `CoachingRecord`, plus `author`, `created_at` and `text`. It can only be added.
  - `training.Course`: `created_by` (foreign key to `User`), title, description, external link, `material` (a file in private storage) and estimated time.
  - `training.TrainingAssignment`: foreign keys `employee`, `course` (`PROTECT`) and `assigned_by`. Also `due_date`, `completed_at` and `completion_note`. A conditional unique constraint on (`employee`, `course`) applies where `completed_at` is null.
  - `goals.Goal`: foreign keys `employee` and `created_by`. Also title, description, success criteria, `target_date`, `status` (Active, Completed or Cancelled) and timestamps.
  - `goals.GoalUpdate`: foreign keys to `Goal` and `author`. Also `created_at`, `text` and `percent` (nullable, with a check constraint of 0–100). It can only be added.
  - `scheduling.TrainingSession`: `supervisor` (foreign key to `User`), title, `start` and `end`, location, notes, `course` (optional foreign key, `PROTECT`), `status` (scheduled or cancelled) and `cancelled_at`. A check constraint requires `end > start`.
  - `scheduling.SessionAttendee`: foreign keys to `TrainingSession` and `employee`. Also `attendance` (Pending, Attended, Absent or Excused). A unique constraint covers (`session`, `employee`).
  - Calculated values that are never stored: overdue training and goals, session type (individual or group), busy day, and a goal's latest percent.
- **URLs** (app-namespaced, using integer primary keys; an employee is addressed by their `User` pk):
  - `/` (`dashboard:home`) shows the dashboard for the user's role.
  - `/accounts/login/`, `/accounts/logout/` (POST) and `/accounts/password/change/`.
  - `/employees/` (directory), `/employees/new/`, `/employees/<pk>/?tab=coaching|training|goals|sessions`, `/employees/<pk>/reset-password/` and `/employees/<pk>/deactivate/`.
  - `/coaching/`, `/coaching/new/`, `/coaching/<pk>/`, plus the `edit/`, `delete/`, `share/`, `acknowledge/`, `addenda/new/` and `follow-up/complete/` actions under it.
  - `/training/courses/`, `/training/courses/new/`, `/training/courses/<pk>/`, plus `edit/`, `delete/` and `material/` (protected download) under it.
  - `/training/assign/`, `/training/assignments/`, `/training/assignments/<pk>/complete/` and `/training/assignments/<pk>/reopen/`.
  - `/goals/`, `/goals/new/`, `/goals/<pk>/`, plus `updates/new/`, `complete/`, `cancel/` and `reopen/` under it.
  - `/sessions/`, `/sessions/new/?date=YYYY-MM-DD`, `/sessions/<pk>/`, plus `edit/`, `cancel/` and `attendance/` under it. The plain session list and detail pages stay after the calendar is built. The list supports filter query parameters, including those the dashboards link to.
  - `/calendar/` (Agenda, the default; `?start=&type=all|individual|group&cancelled=1`) and `/calendar/month/<year>/<month>/`, as in `research/technical-research.md`.
  - Each dashboard count links to the matching feature list URL with filter query parameters, for example `/training/assignments/?status=overdue`.
- **Authorization:**
  - Access is scoped by relationship, through shared scoping helpers in `accounts` that every view uses.
  - Access always goes through the employee's current supervisor.
  - A record outside the user's scope returns 404. A forbidden action on a record within scope returns 403.
  - One shared mixin or decorator, created in Phase 1, returns 403 for a missing or invalid profile. Every app view in later phases reuses it.
  - Every rule is enforced in views and services on the server.
  - All state-changing actions use POST with CSRF protection, including htmx requests, which send the token in a header.
- **Services:**
  - Every write with business rules goes through a service that runs `full_clean()` before saving: onboarding, password reset, deactivation and transfer cleanup, coaching transitions, bulk assignment, scheduling and overlap, and the demo data command.
  - Transactions wrap only the writes that need them.
- **Shared constants:** `DUE_SOON_DAYS = 7` is a setting. The busy-day threshold of 3 is defined in one place in `scheduling`.
- **Demo data:**
  - One management command, `seed`, grows a little in each phase.
  - It is idempotent: it looks up records by natural key, such as username, employee ID or course title, creates only what's missing and leaves existing rows alone.
  - It never flushes, resets or overwrites existing development data, and it has no reset option.
  - All data is fictional, and every record goes through full validation.

## Per-phase workflow (applies to every phase)

1. **TDD checkpoint:** before coding, propose the important behaviors to develop test-first, and wait for your approval.
2. Implement the slice. Use red-green-refactor for the approved behaviors, and add the other required tests listed for the phase.
3. **Gates, all of which must pass:**
   - the full `pytest` suite
   - `ruff format --check`
   - `ruff check`
   - **manual browser verification by you**, using the seed data
4. **Session log:** append to `PROMPTS.md` only when you ask for it. Earlier entries are never rewritten.
5. **Commit and push** to `origin` (GitHub) only after every gate passes and you approve.

---

## Phase 1: Walking skeleton (tooling, layout, sign-in and profiles)

**User stories:** 1, 2, 3, 4, 14, 15, 20

### What to build

A signed-in supervisor or employee lands on a placeholder dashboard for their role, inside the styled base layout.

- Project settings: SQLite IMMEDIATE mode and timeout, time zone, the `DUE_SOON_DAYS` setting, and the six apps registered.
- Tooling: pytest-django, Ruff configuration, django-tailwind-cli with the pinned program and the corporate theme, and htmx served locally.
- The `Profile` model with model validation for the role rules, and a profile inline on the user admin page whose supervisor choice lists only supervisors.
- Styled login and logout, and redirection to the role's dashboard after login.
- The shared profile-check mixin or decorator, which shows a friendly 403 page to users with a missing or invalid profile. Those users can still use admin. Every later app view reuses it.
- The first version of the `seed` command: two supervisors with separate teams and several employees, each with a complete fictional profile.
- The setup compatibility checks listed in the PRD's Further Notes, with the results recorded.

### Acceptance criteria

- [ ] Settings use `America/Chicago`, time-zone-aware datetimes, SQLite `transaction_mode` IMMEDIATE with a timeout of about 20 seconds, and no automatic transaction per request.
- [ ] Django is limited to `>=6.1,<6.2`. Dev dependencies and the django-tailwind-cli 4.10.1 pin are managed through uv. There are no Node or npm files.
- [ ] Tailwind and daisyUI compile through the pinned standalone program, and the corporate theme applies. Compiled CSS and the program are ignored by git.
- [ ] htmx 2.0.x is pinned as a local static file. The exact version, and whether it supports the history-restore setting, are recorded.
- [ ] The PRD's setup compatibility checks are done: program version on Windows, prototype daisyUI classes, the deprecation timeline for the bundled daisyUI program, the compiled CSS location, the htmx version, and the packaging stub decision. Results are noted in the research doc or the README.
- [ ] Ruff is configured with line length 88, migrations excluded, and the I, DJ, UP and B rule sets.
- [ ] `Profile` validation rejects an employee without a supervisor, a supervisor that isn't a supervisor account, and a supervisor that has a supervisor. Tested.
- [ ] Employee ID is required and unique. Tested.
- [ ] No profile is created automatically when a user is saved.
- [ ] The admin user page edits the profile inline, and the supervisor dropdown lists only supervisor accounts.
- [ ] Login lands on `/` for the user's role. Logout is POST only. Unauthenticated requests redirect to login. Tested.
- [ ] The shared profile-check mixin or decorator exists and protects the placeholder dashboards. A user with no profile or an invalid profile gets the 403 page in the app and can still reach admin. Tested.
- [ ] `seed` creates two supervisors and several employees with complete fictional profiles: name, email, employee ID, job title, department, hire date and supervisor. Running it again creates no duplicates and changes no existing rows. Tested.
- [ ] All four gates pass.

---

## Phase 2: Onboarding, passwords, scoping, directory and profile pages

**User stories:** 8, 9, 10, 12, 13, 16, 17, 18, 19, 21, 22, 23, 24, 25, 26, 27, 28

### What to build

A supervisor adds an employee in the app and receives a temporary password shown once. The new employee must choose their own password on first sign-in. The supervisor can reset that employee's password.

The shared scoping helpers are created here, alongside the profile-check mixin from Phase 1, and every later view uses both. Through them, the supervisor sees a directory of only their current employees with search, sort, filters and pagination, and opens a profile page. The profile page has coaching, training, goals and sessions tabs, which show empty states until later phases fill them.

Employees can reach only their own records. Changing an employee's supervisor in admin moves access to the new supervisor right away.

### Acceptance criteria

- [ ] The add-employee form creates the user and profile together in one transaction, as an active employee on the signed-in supervisor's team, after full validation.
- [ ] A random temporary password is shown only on the confirmation page and stored only as a hash. Tested.
- [ ] While `must_change_password` is set, middleware redirects every request except logout and the password-change page. Django's password-change view keeps the session valid and clears the flag. Temporary passwords never expire. Tested.
- [ ] A supervisor's reset gives a new one-time temporary password, sets the flag and ends the employee's existing sessions. It works only for the supervisor's own employees. Tested.
- [ ] The scoping helpers return only the current supervisor's employees, or only the employee themself. Another supervisor's employee returns 404. A forbidden action within scope returns 403. Tested.
- [ ] After a supervisor change in admin, the new supervisor has access and the previous supervisor gets 404. Tested.
- [ ] The directory searches by name, employee ID and job title. It sorts by name or hire date and filters by department and active or inactive status, 25 per page. All of this is kept in query parameters. Tested.
- [ ] The profile page shows name, email, employee ID, job title, department, hire date and supervisor, and has the four tabs. Inactive employees are reachable through the inactive filter.
- [ ] Employees can't reach the directory or other employees' profiles. Tested.
- [ ] `seed` adds enough fictional employees to one supervisor's team (more than 25) to check pagination, across several departments. Existing records are not overwritten.
- [ ] All four gates pass.

---

## Phase 3: Complete coaching workflow

**User stories:** 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44

### What to build

The full coaching lifecycle from start to finish:

1. A supervisor writes a record, as one of the four types, and saves it as a draft.
2. The supervisor edits it, then shares it.
3. The employee sees it and acknowledges it, with an optional comment, on a page that says acknowledgment means receipt and review, not agreement.
4. The record and the comment lock.
5. The supervisor adds dated, attributed addenda and marks the follow-up complete, which records who and when and adds an automatic addendum.

The current supervisor can edit or delete unacknowledged records even when a previous supervisor wrote them, and the author never changes. Coaching lists appear at `/coaching/` and in the profile's coaching tab.

### Acceptance criteria

- [ ] The record type is one of Coaching, Positive Feedback, Corrective Feedback or Check-in, and all four follow the same lifecycle.
- [ ] Model validation rejects a follow-up date earlier than the conversation date, whether it comes from forms, services or the seed. Tested.
- [ ] The author is set when the record is created and never changes, whether through edits or a transfer. Tested.
- [ ] The current supervisor can edit and delete draft and shared-but-unacknowledged records, including a transferred employee's records written by another supervisor. Tested.
- [ ] Editing or deleting after acknowledgment returns 403 or is rejected. Tested.
- [ ] Drafts are excluded from every query an employee can reach, so a direct link returns 404. Tested.
- [ ] An employee can acknowledge only their own shared, unacknowledged records. The page shows the "receipt and review, not agreement" statement. The comment is locked after submission. Tested.
- [ ] Addenda store their own author, timestamp and text, and can be added but not edited or deleted (no routes exist for either). Tested.
- [ ] Follow-up completion records the time and the supervisor and creates an automatic addendum. It's the only change allowed after acknowledgment, and it doesn't touch the locked content. Tested.
- [ ] Every state rule is enforced on the server whatever buttons are shown. Crafted POST requests are refused. Tested.
- [ ] `seed` adds coaching records in every state: draft, shared, acknowledged with a comment, with addenda, with a follow-up due, and with a follow-up completed.
- [ ] All four gates pass.

---

## Phase 4: Training catalog and protected materials

**User stories:** 45, 46, 47, 48, 49

### What to build

Supervisors manage a shared course catalog. Courses can have an uploaded material file, which is stored in private storage with no public URL. The file downloads only through a view that requires sign-in and a valid profile, and it is always sent as an attachment. Only a course's creator can edit or delete it. A course with assignments can't be deleted, and the user sees a friendly message instead.

### Acceptance criteria

- [ ] A course has a title, description, optional external link, optional material, estimated completion time and creator.
- [ ] Only the creator can edit or delete a course. Anyone else gets 403. Tested.
- [ ] Deleting a course that has assignments is blocked with a friendly message, not an error page. Tested, using an assignment created directly in the test.
- [ ] Materials are stored outside the public media folder, and no URL pattern serves them.
- [ ] Downloads: an anonymous user is redirected to login, a user with no profile gets 403, and a valid user gets the file as an attachment. Tested.
- [ ] Uploads are limited to PDF, Word, PowerPoint, Excel, plain text, PNG and JPEG, with HTML and SVG rejected, and to 10 MB at most. Tested.
- [ ] `seed` adds courses from both supervisors, some with links and some with small fictional material files.
- [ ] All four gates pass.

---

## Phase 5: Training assignments, completion, reopening and overdue status

**User stories:** 50, 51, 52, 53, 54, 55, 56, 57

### What to build

A supervisor assigns a course to several of their own employees at once, with a due date. Employees who already have an active assignment for that course are skipped and listed. Employees see their training with overdue items flagged and mark it complete with an optional note. Supervisors reopen completed assignments, and a reopen that would create a duplicate active assignment is refused with a message. This fills the profile's training tab and `/training/assignments/`, including the list filters that the dashboards will link to.

### Acceptance criteria

- [ ] The conditional unique constraint stops a second active assignment of the same course for the same employee, and gives a readable validation message. Tested at both the validation and the database level.
- [ ] Bulk assign runs in one transaction, accepts only the supervisor's own active employees, skips and reports existing active assignments, and turns any database conflict into a message. Tested.
- [ ] The due date is required.
- [ ] Completing an assignment and then assigning the same course again is allowed. Tested.
- [ ] An employee completes only their own assignments, with an optional text note and no file. The completion time is recorded. Tested.
- [ ] The supervisor reopens an assignment after full validation. Reopening into a duplicate is refused with a message. Tested.
- [ ] Overdue is calculated from the due date and whether the assignment is complete, never stored. Tested.
- [ ] Assignments are visible only to the employee and their current supervisor. Tested.
- [ ] The list supports filter query parameters such as status, overdue and employee.
- [ ] `seed` adds open, overdue, completed and reopened assignments.
- [ ] All four gates pass.

---

## Phase 6: Development goals and progress updates

**User stories:** 58, 59, 60, 61, 62, 63, 64, 65, 66

### What to build

A supervisor creates a goal, which the employee sees right away. While the goal is Active, both the employee and the current supervisor post progress updates. Updates are dated and attributed, can have an optional percent, and can't be edited. The goal shows its latest percent. Only the supervisor completes, cancels or reopens a goal, and closed goals are read-only. This fills the profile's goals tab and `/goals/`.

### Acceptance criteria

- [ ] A goal has a title, description, optional success criteria and a required target date. There are no drafts. Tested.
- [ ] Updates can only be added, with no edit or delete routes. They store the author and timestamp. Tested.
- [ ] Percent must be 0–100, enforced by both validation and the database check constraint. Tested.
- [ ] The employee and the current supervisor can post only while the goal is Active. Posting to a completed or cancelled goal is refused. Tested.
- [ ] Only the current supervisor can complete, cancel or reopen a goal. The employee gets 403. Tested.
- [ ] The latest percent shows on the goal. Overdue (Active with a past target date) is calculated, never stored. Tested.
- [ ] The goal list supports filter query parameters such as status and overdue.
- [ ] `seed` adds active, overdue, completed and cancelled goals with updates from both sides.
- [ ] All four gates pass.

---

## Phase 7: Session scheduling and attendance

**User stories:** 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77

### What to build

A supervisor schedules an individual or group uptraining session for their own employees, using plain list and detail pages at `/sessions/`. These pages stay after the calendar arrives in Phase 9. A single scheduling service checks for overlaps inside the same transaction as the write.

- Sessions can link to a course without affecting any assignment.
- Sessions can be cancelled and stay in history.
- Attendance is recorded only after a session ends, and never on cancelled sessions.

Employees see their own sessions read-only, with their own attendance status but not other attendees' statuses. This fills the profile's sessions tab.

### Acceptance criteria

- [ ] End must be after start, enforced by validation and a database check. No scheduling in the past. At least one attendee is required. Attendees must be the supervisor's own active employees. Tested.
- [ ] A duplicate attendee is refused by the unique constraint and validation. Tested.
- [ ] The overlap check runs on create, reschedule and attendee addition, excludes the session being edited, ignores cancelled sessions and allows back-to-back sessions. Each conflicting employee gets an error naming the conflicting session. Tested.
- [ ] Session type (individual or group) is calculated from the number of attendees.
- [ ] The session list supports filter query parameters, such as upcoming, past, cancelled, needs attendance and type, for later dashboard links.
- [ ] Linking a course never completes an assignment. Tested.
- [ ] Cancelling sets the status and `cancelled_at`, with no delete. Cancelled sessions are crossed out and labeled "Cancelled", never shown by color alone.
- [ ] Attendance (Pending by default, then Attended, Absent or Excused) can be recorded only when the current time is at or after the end, and never on cancelled sessions. Tested.
- [ ] Employees can't create, edit, cancel or record attendance. Tested.
- [ ] Employee session pages and partials never reveal other attendees' attendance statuses. Tested.
- [ ] Times are shown in Central time.
- [ ] `seed` adds past and future individual and group sessions, a cancelled session, a day with three or more sessions, and a past session with Pending attendance.
- [ ] All four gates pass.

---

## Phase 8: Deactivation, transfer and reactivation with session cleanup

**User stories:** 5, 6, 7, 11

### What to build

A shared cleanup service runs in one transaction. It removes an employee from future non-cancelled sessions, keeps past attendance, and cancels any future session left with no attendees, keeping it in history.

- A supervisor deactivates one of their own employees, which blocks sign-in and runs the cleanup.
- Changing an employee's supervisor in admin runs the same cleanup against the previous supervisor's sessions.
- An administrator reactivates an account in admin, and the employee's history is intact.

Deactivated employees stay reachable through the directory's inactive filter.

### Acceptance criteria

- [ ] Deactivation works only for the supervisor's own employees and sets the account inactive. Login is then refused. Tested.
- [ ] Cleanup removes the employee from future non-cancelled sessions and keeps past attendance. Tested.
- [ ] A future session left with no attendees is cancelled automatically, with `cancelled_at` set and the session kept. Tested.
- [ ] Open training and active goals are left as they are on deactivation. Tested.
- [ ] A supervisor change in admin triggers the cleanup for the previous supervisor's sessions in one transaction. Past sessions give the previous supervisor no access to the employee's records. Tested.
- [ ] Only an administrator can reactivate, and supervisors have no reactivate action. History is intact after reactivation. Tested.
- [ ] `seed` adds one deactivated employee.
- [ ] All four gates pass.

---

## Phase 9: Calendar Agenda and Month views with htmx

**User stories:** 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93

### What to build

The calendar becomes the main way to view sessions, with Agenda (`/calendar/`) and Month tabs that each have their own URL. The plain `/sessions/` list and detail pages from Phase 7 stay available. It follows the approved prototype decisions in `prototypes/calendar-decisions.md` for layout and behavior, but the prototype code itself isn't copied.

- **Agenda:** 14 days from the selected date, grouped by day. Each day shows Today and busy markers, plus a separate Schedule action on future days for supervisors. Session details expand within the server-rendered page. Alongside are a compact month calendar with markers, All, Individual and Group filters, a Show cancelled toggle, and statistics for the next seven days.
- **Compact calendar:** selecting a date there only changes the Agenda's start date. It never opens the session form.
- **Month:** a full grid showing up to three sessions per cell, with a "+N more" link to the full day list.
- **Navigation:** htmx loads partials and updates browser history. Every link also works without JavaScript.
- **Scheduling from the calendar:** for supervisors, the Agenda's Schedule action on a future day and a future date in the full Month view each open the new-session form with that date filled in.
- **Employees** get both views limited to their own sessions, with no actions.

### Acceptance criteria

- [ ] The Agenda is at `/calendar/` and covers exactly 14 days from `start`, which defaults to today. Tested.
- [ ] Selecting a date in the compact month calendar changes the Agenda's start date and doesn't open the session form.
- [ ] A day with three or more active sessions is busy, using the single threshold constant. Tested.
- [ ] The type filter and the show-cancelled setting are applied and kept in query parameters. Tested.
- [ ] The statistics cover the next seven days from today, using `DUE_SOON_DAYS`: active, group, individual, cancelled and busiest day. Tested.
- [ ] Expanded details show the type, linked course, Central time, location, attendees with attendance and the supervisor actions. For employees, details show only their own attendance. Tested.
- [ ] The Month view at `/calendar/month/<year>/<month>/` shows up to three sessions per cell with an icon-plus-color type indicator and a "+N more" link to the day list. Previous, next and Today controls work.
- [ ] Cancelled sessions are crossed out and labeled in both views.
- [ ] For supervisors, the Agenda's Schedule action on future days and future dates in the Month view link to `/sessions/new/?date=…`. The server still validates the date, and past dates are refused. Tested.
- [ ] The plain `/sessions/` list and detail pages still work, with the same scoping and filters.
- [ ] htmx: a partial is returned only when `HX-Request` is present and `HX-History-Restore-Request` is absent. Otherwise the full page is returned. Responses vary on both headers. Tested.
- [ ] The history-restore setting is disabled if the pinned htmx supports it. Back, refresh and bookmarks restore the same view.
- [ ] htmx POST requests send the CSRF token in a header.
- [ ] Scoping: supervisors see their own sessions, and employees see only the sessions they attend, with no schedule, cancel or attendance actions and no clickable dates. Tested.
- [ ] Calendars show only uptraining sessions, not training deadlines or goal dates.
- [ ] All four gates pass.

---

## Phase 10: Dashboards, demo data completion and README documentation

**User stories:** 94, 95, 96, 97, 98, 99, 100, 101, 102

### What to build

The placeholder dashboards become real.

- **Supervisor dashboard:**
  - **Needs Attention:** overdue training, overdue goals, unacknowledged shared coaching, follow-ups that are due or past, and ended, non-cancelled sessions with an attendee still Pending.
  - **This Week:** sessions, training due and goal targets in the next seven days.
  - **Team roster:** counts for each employee.
  - **My Drafts.**
- **Employee dashboard:**
  - **Action Needed:** coaching to acknowledge, and open training by due date with overdue items flagged.
  - Upcoming sessions.
  - Active goals with their latest percent and target date.

Every count links to the matching filtered list using the same scoping (session counts link to the plain `/sessions/` list), and deactivated employees are excluded throughout. The `seed` command is finished so every workflow can be demonstrated. The README documents setup, the demo accounts and how to run the gates.

- **Navigation and responsive layout:** deferred from Phase 6. With the Goals link added, the top navigation wraps to two lines at about 1280 px wide and three at about 1024 px. Rework the navigation and page layouts so they fit cleanly at desktop, tablet and phone widths.
- **Demo-readiness review:** deferred from Phase 6. Review manually created test data and placeholder content in the development database, such as the placeholder progress notes on goal #13 from Phase 6 browser testing, and decide with the user what to keep, restore from backup or replace before any demonstration. Nothing is deleted or changed without the user's approval.

### Acceptance criteria

- [ ] Needs Attention lists every category in the PRD. An ended, non-cancelled session appears only while at least one attendee is Pending. Cancelled sessions never appear. Tested.
- [ ] This Week uses `DUE_SOON_DAYS`. Tested.
- [ ] The roster shows open training, active goals and unacknowledged coaching for each employee, each linked to the profile. My Drafts lists the supervisor's own drafts.
- [ ] Employee Action Needed lists coaching to acknowledge and open training sorted by due date with overdue items flagged. Upcoming sessions don't reveal other attendees' attendance. Active goals show their latest percent and target date. Tested.
- [ ] Each count links to a filtered list whose results match the count under the same scoping. Tested.
- [ ] Deactivated employees are excluded from dashboards and Needs Attention. Tested.
- [ ] `seed` is complete. It has at least two supervisors with separate teams and several employees, and covers every coaching state, assignment state, goal state and session type: individual, group, busy day, cancelled, past and future. It also includes the deactivated employee. It is idempotent, never overwrites existing data and validates every record.
- [ ] The README documents setup (uv and the Tailwind build), running the `seed` command, the fictional demo accounts and their passwords, and the test, format and lint commands.
- [ ] A final pass confirms every PRD test-coverage item exists in the suite.
- [ ] The navigation no longer wraps awkwardly, and every page stays usable at desktop (1280 px and 1024 px), tablet and phone widths. Checked in the browser.
- [ ] A demo-readiness review lists manually created test data and placeholder content in the development database, and the user approves what is kept, restored or replaced before it changes.
- [ ] All four gates pass.

---

## User story coverage

| Phase | Stories |
|---|---|
| 1 | 1–4, 14, 15, 20 |
| 2 | 8–10, 12, 13, 16–19, 21–28 |
| 3 | 29–44 |
| 4 | 45–49 |
| 5 | 50–57 |
| 6 | 58–66 |
| 7 | 67–77 |
| 8 | 5, 6, 7, 11 |
| 9 | 78–93 |
| 10 | 94–102 |

All 102 stories are assigned, each to exactly one phase.
