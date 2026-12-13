# TeamTrack: Product Requirements Document

**Status:** Approved (2026-12-10)
**Date:** 2026-12-10
**Sources:** grill-me design interview (2026-12-10), `research/technical-research.md` (including Revision 1), `prototypes/calendar-decisions.md`
**Scope changes:** the requirements below are kept as originally approved. Approved changes made during implementation are listed in "Scope changes" at the end of this document.

---

## Problem Statement

A supervisor who manages a team is responsible for each person's coaching, training and development, but the records are scattered across notes, email, spreadsheets and memory. A supervisor can't easily answer basic questions:

- Which coaching conversations still haven't been acknowledged?
- Who is behind on assigned training?
- Which development goals are overdue?
- Which uptraining sessions are coming up this week, and which days are overloaded?

When records live in editable documents, nobody can prove what was said in a coaching conversation, what an employee actually saw, or whether a record was changed afterward.

Employees have the opposite problem. They don't have one place to see the coaching they've received, the training they owe, their goals, or the sessions they're expected to attend. They have no formal way to acknowledge a coaching record, respond to it, or report progress.

## Solution

TeamTrack is a web application where supervisors manage their own team's development records and employees see and act on their own records.

- **Supervisors** add employees to their team and maintain profiles. They write coaching and feedback records, which can be drafted privately, then shared and acknowledged. They assign training from a shared course catalog, schedule individual and group uptraining sessions on a calendar, and set development goals. A dashboard highlights what needs attention: overdue training and goals, unacknowledged coaching, due follow-ups, and sessions with no attendance recorded.
- **Employees** see only their own records. They acknowledge coaching (with an optional comment), mark training complete, post progress updates on goals, and see the sessions they're scheduled for.
- **Administrators** use Django's admin to create supervisor accounts, transfer employees between supervisors, and reactivate accounts.

The system protects the integrity of the record. Acknowledged coaching is locked and can only be corrected through dated, attributed addenda. Goal updates can only be added, never edited. Cancelled sessions remain in history. Every permission and business rule is enforced on the server, not just by hiding buttons.

---

## User Stories

### Accounts, roles and access

1. As an administrator, I want to create supervisor accounts in Django admin, so that only authorized people can manage a team.
2. As an administrator, I want to edit a user's profile (role, supervisor, employee ID, job title, department, hire date) alongside the user account in admin, so that account setup happens in one place.
3. As an administrator, I want the supervisor choice to list only supervisor accounts, so that I can't assign an employee to another employee.
4. As an administrator, I want the system to reject invalid role assignments (an employee without a supervisor, a supervisor with a supervisor, or a supervisor that isn't a supervisor account), so that the team structure stays valid.
5. As an administrator, I want to transfer an employee to a different supervisor, so that the team structure matches the organization.
6. As an administrator, I want a transferred employee to be removed automatically from the previous supervisor's future sessions, with past attendance kept, and any future session left with no attendees cancelled automatically and kept in history, so that the old supervisor doesn't keep scheduled access to someone who left their team.
7. As an administrator, I want to reactivate a deactivated account, so that a returning employee can sign in again with their history intact.
8. As a supervisor, I want to add a new employee to my team with an in-app form, so that I don't have to wait for an administrator.
9. As a supervisor, I want the system to generate a temporary password and show it to me once when I create an employee, so that I can give it to them without inventing one.
10. As a supervisor, I want to reset the password of an employee on my team to a new temporary password, so that I can help someone who is locked out without email.
11. As a supervisor, I want to deactivate an employee on my team, so that a departed employee can no longer sign in while their records are preserved.
12. As an employee, I want to be required to choose my own password the first time I sign in with a temporary password, so that only I know my password.
13. As an employee, I want my temporary password to keep working until I change it or my supervisor resets it again, so that I'm not locked out by an expiry.
14. As a user, I want to sign in and land on the dashboard for my role, so that I see what matters to me immediately.
15. As a user, I want to sign out securely, so that nobody else can use my session on a shared computer.
16. As a supervisor, I want to see only my own current employees and their records, so that other teams' information stays private.
17. As an employee, I want to see only my own records, so that my information stays private and I'm not shown other people's information.
18. As a supervisor who receives a transferred employee, I want to see that employee's full history, so that I can continue their development without gaps.
19. As a previous supervisor, I want to lose access to a transferred employee's records, so that access always reflects the current reporting line.
20. As a user whose account has no valid profile, I want a clear "access denied" page instead of an error, so that I know to contact an administrator.

### Employee directory and profiles

21. As a supervisor, I want a directory of my employees, so that I can find anyone on my team quickly.
22. As a supervisor, I want to search the directory by name, employee ID or job title, so that I can find a specific person.
23. As a supervisor, I want to sort the directory by name or hire date, so that I can scan it in a useful order.
24. As a supervisor, I want to filter the directory by department and by active or inactive status, so that I can focus on a subset or review former employees.
25. As a supervisor, I want the directory paginated at 25 employees per page, so that it stays fast and readable.
26. As a supervisor, I want each employee's profile to show their name, email, employee ID, job title, department, hire date and assigned supervisor, so that I have their key details in one place.
27. As a supervisor, I want the employee profile to have tabs for coaching, training, goals and sessions, so that I can review everything about one person from one page.
28. As a supervisor, I want deactivated employees to stay reachable through the inactive filter, so that I can still review their history.

### Coaching and feedback

29. As a supervisor, I want to record a coaching conversation as one of four types (Coaching, Positive Feedback, Corrective Feedback or Check-in), so that records are categorized consistently.
30. As a supervisor, I want each coaching record to capture the employee, the conversation date, discussion notes, optional expectations or next steps, and an optional follow-up date that can't be earlier than the conversation date, so that the conversation is fully documented.
31. As a supervisor, I want the record to permanently show me as its author, so that there's accountability for who documented it.
32. As a supervisor, I want to save a coaching record as a draft, so that I can finish it later without the employee seeing unfinished text.
33. As a supervisor, I want to share a draft with the employee when it's ready, so that they can review and acknowledge it.
34. As an employee's current supervisor, I want to edit that employee's coaching records while they're drafts or shared but not yet acknowledged, even if another supervisor wrote them, with the original author unchanged, so that I can fix mistakes before acknowledgment.
35. As an employee's current supervisor, I want to delete that employee's coaching records only before they're acknowledged, so that acknowledged history can't be erased.
36. As an employee, I want to acknowledge a shared coaching record, with an optional comment, so that I can confirm I received and reviewed it and give my side.
37. As an employee, I want the acknowledgment to state clearly that it confirms receipt and review, not agreement, so that acknowledging doesn't imply I agree.
38. As an employee, I want my acknowledgment comment to be locked once submitted, so that the record shows exactly what I said at the time.
39. As a supervisor, I want an acknowledged record and the employee's comment to be locked against editing, so that the record can be trusted.
40. As a supervisor, I want to add dated addenda to an acknowledged record, each showing who wrote it, so that I can correct or add information without changing the original.
41. As a supervisor, I want to mark a follow-up complete, recording when and by whom, so that it stops appearing under Needs Attention.
42. As a supervisor, I want marking a follow-up complete to add an automatic addendum, so that the completion is documented without changing the original content.
43. As an employee, I want drafts never to be visible to me, even through a direct link, so that I only see finished records.
44. As a supervisor, I want edit, delete and acknowledge restrictions enforced by the server, so that nobody can get around them by crafting a request.

### Training

45. As a supervisor, I want a shared training catalog where each course has a title, description, optional external link, optional uploaded material and estimated completion time, so that courses are defined once and reused.
46. As a supervisor, I want to edit or delete only the courses I created, so that other supervisors' courses stay intact.
47. As a supervisor, I want courses that have assignments to be protected from deletion, so that assignment history isn't lost.
48. As a user with a valid profile, I want to download course materials only when signed in, so that training content isn't publicly available.
49. As a supervisor, I want uploads limited to safe document and image types and a maximum size, so that course materials can't be used to deliver harmful files.
50. As a supervisor, I want to assign a course to several of my employees at once with a required due date, so that assigning team-wide training is quick.
51. As a supervisor, I want the system to skip employees who already have an active assignment for that course and tell me who was skipped, so that nobody gets a duplicate.
52. As an employee, I want to see my assigned training with due dates and overdue items flagged, so that I know what to do next.
53. As an employee, I want to mark an assignment complete with an optional note, recording the completion time, so that my supervisor knows I've finished.
54. As a supervisor, I want to reopen a completed assignment for one of my employees, so that I can ask for the training to be redone.
55. As a supervisor, I want to see a clear message if reopening would create a duplicate active assignment, so that the duplicate rule is enforced without an error page.
56. As a supervisor and employee, I want "overdue" calculated from the due date and completion status, so that it's always accurate.
57. As an employee, I want my training assignments visible only to me and my current supervisor, so that my training record stays private.

### Development goals

58. As a supervisor, I want to create a development goal for an employee with a title, description, optional measurable success criteria and a required target date, so that expectations and deadlines are clear.
59. As an employee, I want to see my goals as soon as they're created, so that I can start working on them.
60. As an employee, I want to post dated progress updates on my active goals, optionally with a percent complete from 0 to 100, so that my supervisor can follow my progress.
61. As a supervisor, I want to post my own updates on an employee's active goal, so that the goal becomes a running conversation.
62. As a user, I want each update to show its author and timestamp and to be impossible to edit or delete, so that the progress history is trustworthy.
63. As a user, I want the goal to show its latest percent complete, so that its progress is visible at a glance.
64. As a supervisor, I want to be the only one who can complete, cancel or reopen a goal, so that the final status reflects my judgment.
65. As a user, I want completed and cancelled goals to be read-only until reopened, so that closed goals don't change.
66. As a supervisor, I want overdue goals identified from an active status and a past target date, so that I can follow up on missed deadlines.

### Uptraining sessions and calendar

67. As a supervisor, I want to schedule individual or group uptraining sessions for my own employees, with a title, date, start and end time, location or meeting link, and optional notes, so that training time is planned.
68. As a supervisor, I want to optionally link a session to a catalog course without completing any assignment, so that the session's purpose is clear while training completion stays separate.
69. As a supervisor, I want the system to reject a session whose end time isn't after its start time, so that schedules are valid.
70. As a supervisor, I want the system to reject scheduling an employee into overlapping active sessions, with the conflicting session named, so that nobody is double-booked.
71. As a supervisor, I want back-to-back sessions (one ending when the next starts) to be allowed, so that tight schedules still work.
72. As a supervisor, I want the system to require at least one attendee on every new session and to prevent adding the same employee twice, so that the attendee list is accurate.
73. As a supervisor, I want sessions with one attendee shown as individual and sessions with several attendees shown as group, so that the session type is obvious.
74. As a supervisor, I want to cancel a session while keeping it in history, so that the record of what was planned survives.
75. As a supervisor, I want to record attendance as Pending, Attended, Absent or Excused only after a session has ended, so that attendance reflects what actually happened.
76. As a supervisor, I want attendance recording blocked for cancelled sessions, so that cancelled sessions can't show attendance.
77. As an employee, I want to see the sessions I'm assigned to, read-only, including my own attendance status but not other attendees' attendance statuses, so that I know where to be and when while others' attendance stays private.
78. As a supervisor, I want the calendar to open in an Agenda view showing 14 days starting from the selected date, grouped by day, so that I can understand upcoming training at a glance.
79. As a supervisor, I want each agenda day to show a "Today" marker, a busy-day indicator and a schedule action for future days, so that I can spot workload and act quickly.
80. As a supervisor, I want a day with three or more active (non-cancelled) sessions marked as busy, so that overloaded days stand out.
81. As a supervisor, I want to expand a session in the agenda to see its type, linked course, time, location, attendees with attendance status, and actions, so that I can review details without leaving the page.
82. As a supervisor, I want a compact month calendar next to the agenda, with previous, next and Today controls and per-day session markers, so that I can jump to any date.
83. As a supervisor, I want to filter the agenda by All, Individual or Group sessions and toggle Show cancelled, so that I can focus on what I'm looking for.
84. As a supervisor, I want statistics for the next seven days (active sessions, group, individual, cancelled and busiest day), so that I can judge the week's workload.
85. As a supervisor, I want a separate Month view showing every day's session times and titles, individual and group indicators, and visibly cancelled sessions, so that I can plan the whole month.
86. As a supervisor, I want busy days in the Month view to show the first few sessions and a "+N more" link to the full day list, so that cells stay readable.
87. As a supervisor, I want to switch between the Agenda and Month views with tabs, so that I can move between detail and overview.
88. As a supervisor, I want to click a future date to open the new-session form with that date filled in, so that scheduling takes fewer steps.
89. As a supervisor, I want past dates to be unavailable for scheduling, so that sessions can't be created in the past.
90. As a user, I want cancelled sessions crossed out and labeled "Cancelled" (not identified by color alone), so that they're unmistakable.
91. As a user, I want calendar navigation and view switching to happen without a full page reload, while Back, refresh and bookmarks still return to the same view, so that the calendar feels fast and stays reliable.
92. As a user, I want all times shown in Central time, so that everyone reads the same schedule.
93. As an employee, I want the same Agenda and Month views limited to my own sessions, without scheduling, cancel or attendance actions, so that I can plan my time.

### Dashboards

94. As a supervisor, I want a Needs Attention section listing overdue training, overdue goals, shared coaching waiting for acknowledgment, coaching follow-ups that are due or past, and ended, non-cancelled sessions with at least one attendee still marked Pending, so that I know what to act on.
95. As a supervisor, I want a This Week section showing upcoming sessions and training and goal deadlines in the next seven days, so that I can plan ahead.
96. As a supervisor, I want a team roster showing each employee's open training, active goals and unacknowledged coaching counts, linked to their profile, so that I can see who needs support.
97. As a supervisor, I want a My Drafts section listing my unfinished coaching records, so that I don't forget to share them.
98. As an employee, I want an Action Needed section listing coaching to acknowledge and open training sorted by due date with overdue items flagged, so that I know what to do first.
99. As an employee, I want to see my upcoming sessions and my active goals with their latest percent and target date, so that my plans are in one place.
100. As a user, I want each dashboard count to link to the matching filtered list, so that I can go straight from a number to the items.
101. As a supervisor, I want deactivated employees left off dashboards and Needs Attention, so that I'm not reminded about people who have left.

### Demo and evaluation

102. As an evaluator, I want demo supervisor and employee accounts with fictional data, so that I can try every workflow without real personal information.

---

## Implementation Decisions

### Platform and tooling
- **Framework:** Django 6.1, constrained to at least 6.1 and below 6.2. The current install is 6.1.4. **Python:** 3.14.7. Dependencies are managed with uv.
- **Database:** SQLite, with the SQLite transaction mode set to IMMEDIATE and a lock timeout of about 20 seconds, so that writers queue in order instead of failing. Requests are not automatically wrapped in transactions. Transactions wrap only the write operations that need them.
- **Time:** time-zone-aware datetimes, with the project time zone set to America/Chicago.
- **Styling:** `django-tailwind-cli` pinned to 4.10.1, using the standalone build program that already includes Tailwind and daisyUI (the same approach as the ThoughtTronix coursework). The program version is pinned explicitly. **No Node or npm dependencies.** daisyUI uses the **corporate** theme. Compiled CSS and the downloaded program are not committed to git.
- **HTMX:** htmx 2.0.x, pinned and stored locally as a static file, with no CDN and no `django-htmx`. Views read the htmx request headers directly.
- **Testing and quality:** pytest with pytest-django, and Ruff for formatting and linting, configured to match the ThoughtTronix conventions (line length 88, migrations excluded, import sorting plus the Django, pyupgrade and bugbear rule sets).

### Applications (feature-based)
- **accounts:** profiles, roles, onboarding, password handling, deactivation, the access-control mixins and scoping helpers, the employee directory and profile pages, and the htmx request helper.
- **coaching:** coaching records, addenda, acknowledgment and follow-ups.
- **training:** the course catalog, protected material downloads and assignments.
- **goals:** goals and progress updates.
- **scheduling:** sessions, attendees, attendance and the Agenda and Month calendar views.
- **dashboard:** the supervisor and employee dashboards and the filtered lists they link to.

### Accounts and authorization
- **Profile:** a one-to-one profile linked to Django's built-in User. Fields:
  - role (supervisor or employee)
  - supervisor (a link to another user, restricted to supervisors and protected from deletion)
  - employee ID (required, unique)
  - job title (required)
  - department (optional)
  - hire date (optional)
  - a "must change password" flag

  Name and email come from the User.
- **Profile validation:** employees must have a supervisor whose role is supervisor, and supervisors must have no supervisor. The rule lives in the profile's model validation. Every service and the demo-data command run full model validation before saving, because Django's save does not validate automatically.
- **No automatic profile creation on user save.** The required, unique employee ID can't be generated automatically. Instead:
  - The supervisor's add-employee service creates the user and profile together in one transaction.
  - Administrators use a profile inline on the user admin page.
  - A user without a valid profile (for example, a superuser created from the command line) gets a 403 page in the app but can still use admin.
- **Access model:** access is scoped by relationship, not by Django object permissions, which Django does not implement.
  - Shared scoping helpers return the current user's visible employees and records, and every view uses them.
  - Access always goes through the employee's **current** supervisor, so records follow the employee on transfer.
  - **Records outside the user's scope return 404.** **Forbidden actions on records within scope return 403.**
  - A single shared mixin or decorator rejects users with a missing or invalid profile with a 403.
- **Onboarding:** the supervisor's add-employee form creates an active employee on that supervisor's team. The app generates a random temporary password and shows it **once** on the confirmation page. The password is stored only as a hash and is never shown again.
- **Forced password change:** while the "must change password" flag is set, middleware sends every request (except logout and the password-change page) to the password-change page. Django's password-change view is reused so the session stays valid, and the flag is cleared on success. Temporary passwords have **no time-based expiry**.
- **Password reset by a supervisor:** generates a new temporary password, shown once, sets the flag, and logs out the employee's existing sessions (Django does this automatically when a password changes).
- **Deactivation:** the supervisor (for their own employees) sets the account to inactive. Django's default login backend then refuses login. The employee is removed from future non-cancelled sessions. Any future session left with **no attendees is cancelled automatically** (status and cancelled-at timestamp set, kept in history, never deleted). Open training and active goals stay as they are. Deactivated employees drop off dashboards and Needs Attention but stay visible through the directory's inactive filter. **Only an administrator can reactivate.**
- **Transfer:** admin only. When an employee's supervisor changes, a service removes them from the previous supervisor's future non-cancelled sessions and keeps past attendance. Any future session left with **no attendees is cancelled automatically** and kept in history. Transfer and deactivation share this cleanup service, which runs in one transaction. Past sessions give the previous supervisor no access to the employee's other records.
- **Login and logout:** Django's built-in login and logout views, styled with daisyUI. Logout uses POST. After login, users go to their role's dashboard, unless a password change is required first.

### Employee directory and profile
- **Directory:** search by name, employee ID or job title; sort by name or hire date; filter by department and active status; **25 per page**. Search, sort, filter and page are all kept in query parameters.
- **Profile page:** tabs for coaching, training, goals and sessions, scoped as described above.

### Coaching
- **Record fields:**
  - employee
  - author (set when the record is created and never changed)
  - type: Coaching, Positive Feedback, Corrective Feedback or Check-in
  - conversation date
  - discussion notes
  - optional expectations or next steps
  - optional follow-up date
  - status: draft or shared
  - acknowledged-at timestamp
  - employee comment
  - follow-up completed-at timestamp and the supervisor who completed it
- **Lifecycle:**
  - Draft: editable and deletable by the **employee's current supervisor**.
  - Shared but unacknowledged: editable and deletable by the **employee's current supervisor**.
  - This applies even when a previous supervisor wrote the record. The **author is never changed** by edits or by a transfer.
  - Acknowledged: content and comment are locked.
  - All four types follow the same lifecycle.
- **Validation:** the follow-up date, when given, can't be earlier than the conversation date. It's checked in model validation, so it applies to forms, services and demo data.
- **Drafts** are excluded from every query an employee can reach, so a direct link to a draft returns 404.
- **Acknowledgment:** the employee acknowledges a shared record with an optional comment. The page states clearly that acknowledging confirms receipt and review, not agreement. After acknowledgment, neither party can change the content or the comment.
- **Addenda:** a separate record with its own author, timestamp and text. They can be added but never edited or deleted.
- **Follow-up completion:** a separate workflow action that records the time and the supervisor, and creates an automatic addendum. It is the only change allowed on an acknowledged record, and it doesn't touch the locked content.
- All state and lock rules are enforced in views and services, which return 403 or reject the change regardless of which buttons are shown.

### Training
- **Course fields:** title, description, optional external link, optional uploaded material, estimated completion time and creator. Only the creator can edit or delete a course. Assignments block course deletion, which is reported with a friendly message instead of an error page.
- **Protected materials:**
  - Stored in their own file storage outside the public media folder, with no public URL route.
  - Served through a download view that requires **sign-in and a valid profile**, and always sends the file as a download (attachment).
  - Uploads are limited to an allowlist of document and image types: PDF, Word, PowerPoint, Excel, plain text, PNG and JPEG. HTML and SVG are not allowed.
  - Maximum size is **10 MB**, enforced by validation.
- **Assignment fields:** employee, course, required due date, assigned-by, completion timestamp and optional completion note.
- **No duplicate active assignments:** a database-level conditional uniqueness rule prevents more than one active (incomplete) assignment of the same course per employee, and it has a readable validation message.
- **Bulk assign:** the supervisor chooses a course, several of their own employees and a due date. In one transaction, employees who already have an active assignment are skipped and reported. The database rule is still the backstop, and any conflict it raises is turned into a message instead of an error page.
- **Completion:** the employee marks the assignment complete with an optional text note (no file uploads on completion). The supervisor can reopen it, which runs full validation so a reopen that would create a duplicate active assignment is rejected with a message.
- **Overdue** is calculated from the due date and completion status, never stored.

### Goals
- **Goal fields:** employee, created-by, title, description, optional success criteria, **required** target date, status (Active, Completed or Cancelled) and timestamps. Supervisors create goals. There are no drafts, so goals are visible immediately.
- **Progress updates:** author, timestamp, text and an optional percent from 0 to 100 (also enforced by a database check rule). Updates can only be added, never edited or deleted. Both the employee and their current supervisor can post while the goal is Active. The goal shows the latest percent.
- **Status:** only the current supervisor completes, cancels or reopens a goal. Completed and cancelled goals are read-only until reopened.
- **Overdue** means Active with a target date in the past. It is calculated, never stored.

### Sessions and attendance
- **Session fields:** owning supervisor, title, start and end (timezone-aware), location or meeting link, optional notes, optional linked course, status (scheduled or cancelled) and cancelled-at timestamp.
- **Attendee:** links a session and an employee, with an attendance status of Pending (the default), Attended, Absent or Excused. A database uniqueness rule prevents the same employee appearing twice on a session.
- **Type:** a session is individual when it has one attendee and group when it has several. This is calculated, not stored.
- **Validation:**
  - End must be after start, checked both by validation and by a database check rule.
  - No scheduling in the past.
  - **At least one attendee is required** when creating a session.
  - Attendees must be the supervisor's own active employees.
- **Overlap rule:**
  - A single scheduling service checks for conflicts inside the same transaction as the write.
  - A conflict is any active (non-cancelled) session for the same employee that starts before the new end and ends after the new start. Back-to-back sessions are allowed.
  - It runs on create, reschedule and attendee addition, and excludes the session being edited.
  - Each conflicting employee gets an error naming the conflicting session.
  - SQLite has no row locking, so the IMMEDIATE transaction mode is what prevents two simultaneous bookings from both getting through.
- **Cancel:** sets the status and timestamp. The session is never deleted.
- **Attendance:** can only be recorded when the current time is at or after the session's end, and never on cancelled sessions. Employees can't create, change, cancel or record attendance.
- **Attendance visibility:** an employee sees the session's details and **their own** attendance status, but **not other attendees' individual attendance statuses**. Supervisors see every attendee's status on their own sessions. This applies to every page and partial that shows a session, including the calendar views, the employee's dashboard and the employee profile's sessions tab.

### Calendar
- **Two views, switched with Agenda and Month tabs.** Both use the same session data, scoping and scheduling rules.
- **Agenda (default):**
  - **14 days starting from the selected date** (the default is today), grouped by day.
  - Each day header shows the date, a Today marker, a busy indicator and, for supervisors on future days only, a schedule action.
  - Session rows show time, title, attendee summary, location and type, with cancelled sessions crossed out and labeled.
  - **Expandable details are included in the server-rendered page** and expand or collapse without another request. They show type, linked course, time (Central), location, attendees with attendance status, and the supervisor actions (record attendance, edit, cancel).
  - A compact month calendar with previous, next and Today controls; selecting a date moves the agenda to start there; per-day markers show volume and busy days.
  - Filters: All, Individual or Group, and **Show cancelled**.
  - **Statistics for the next seven days starting today:** active sessions, group, individual, cancelled and busiest day.
- **Busy day:** three or more active (non-cancelled) sessions. The threshold is defined in one place.
- **Month:**
  - Full month grid with previous, next and Today controls.
  - Each cell shows up to three sessions with time, title and an individual or group indicator (icon plus color, never color alone), with cancelled sessions crossed out and labeled.
  - "+N more" opens that day's full list.
  - For supervisors, clicking a future date opens the new-session form with that date filled in. Clicking a session opens its details.
- **URLs and state:**
  - Agenda and Month each have their own URL.
  - The agenda's start date, type filter and show-cancelled setting are query parameters, and the Month view's year and month are part of its URL.
  - The new-session form accepts a prefilled date through a query parameter, and the server still validates it.
- **HTMX behavior:**
  - Navigation, filter changes and tab switches load partials with HTMX and update the browser history. Every link also has a normal URL that works without JavaScript.
  - A view returns a partial only when the htmx request header is present **and** the history-restore header is absent. Otherwise it returns the full page.
  - Responses from these views vary on both headers.
  - htmx's "send history-restore requests as htmx requests" setting is turned off if the pinned version supports it.
  - HTMX POST requests send the CSRF token in a request header.
- **Employees** get both views limited to sessions they attend, with no scheduling, cancel or attendance actions and no clickable dates. Expanded details show only their own attendance status.
- The calendar shows uptraining sessions only. Training deadlines and goal target dates appear on dashboards.

### Dashboards
- **The "due soon" window is seven days**, defined once as a setting and used by the dashboards, the This Week section and the agenda statistics.
- **Supervisor dashboard:**
  - **Needs Attention:** overdue training, overdue goals, shared coaching not yet acknowledged, coaching follow-ups due or past and not completed, and **ended, non-cancelled sessions with at least one attendee still marked Pending**.
  - **This Week:** sessions, training due and goal targets in the next seven days.
  - **Team roster:** per-employee counts of open training, active goals and unacknowledged coaching.
  - **My Drafts.**
- **Employee dashboard:**
  - **Action Needed:** coaching to acknowledge, and open training by due date with overdue items flagged.
  - Upcoming sessions.
  - Active goals with latest percent and target date.
- Every count links to a filtered list that uses the same scoping. Deactivated employees are excluded.

### Demo data
- A management command loads fictional supervisors, employees, courses, assignments, coaching records (in every lifecycle state), goals with updates and sessions (individual, group, busy days, cancelled, past and future). It runs full validation on every record.
- **Documented demo accounts:** at least two supervisors with separate teams, to demonstrate isolation, and several employees.
- No real personal data.

### Testing strategy
- **Test-driven development** for important business rules and authorization behavior. pytest-django tests call URLs and services directly (GET and POST), not just the visible user interface.
- **Required coverage:**
  - **Authorization:** another supervisor's employee or record returns 404; employee access to drafts returns 404; forbidden actions within scope return 403; a missing or invalid profile returns 403; protected downloads (anonymous user redirected to login, no profile returns 403, valid user gets a download); an employee's session pages and partials don't reveal other attendees' attendance statuses.
  - **Coaching:** state and lock rules (edit or delete after acknowledgment refused; comment locked; addenda can't be changed; follow-up completion creates an addendum); the current supervisor can edit and delete a transferred employee's unacknowledged records while the author stays unchanged; a follow-up date before the conversation date is rejected.
  - **Training:** duplicate active assignment refused at both the validation and database level; completing then reassigning allowed; reopen into a duplicate refused; bulk-assign skip report; course delete protection; creator-only course edits.
  - **Sessions:** overlap (including back-to-back allowed and cancelled sessions ignored); end after start; no past scheduling; at least one attendee required; duplicate attendee; attendance only after the session ends and never on cancelled sessions.
  - **Goals:** updates can only be added; percent range; status changes by supervisor only.
  - **Accounts:** password-change redirect, temporary password stored hashed, deactivation blocks login, transfer and deactivation session cleanup (including automatic cancellation of a future session left with no attendees, with its history kept).
  - **HTMX:** full page versus partial versus history-restore response, and both headers present in Vary.
  - **Calendar:** 14-day agenda range, seven-day statistics, busy threshold, filters and scoping.
  - **Dashboards:** an ended, non-cancelled session appears under Needs Attention only while at least one attendee is still Pending, and cancelled sessions never appear there.
- **No automated browser testing.**
- **Every phase must pass four checks before it is committed and pushed:** the full test suite, Ruff formatting, Ruff linting, and **manual browser verification**.

### Security
- Django's CSRF protection is used everywhere, including HTMX requests. The security middleware stays enabled.
- Uploaded files are protected as described under Training.
- Temporary passwords are hashed and never stored in plain text.

---

## Out of Scope

- Payroll and timekeeping
- Shift scheduling
- HR system integrations
- External calendar integrations (Google, Outlook, iCal)
- Email notifications (the dashboard is the notification center), and email-based password reset
- Recurring sessions
- Multiple organizations
- Additional roles beyond Administrator, Supervisor and Employee (no manager or HR role)
- Employee-proposed goals and approval workflows
- Drafts for goals
- Per-user time zones
- Time-based expiry of temporary passwords
- File uploads on training completion
- Automatic completion of training assignments from session attendance
- Drag-and-drop rescheduling, and week or day calendar grids
- Automated browser testing
- Production deployment, a production web server, and serving uploads from a separate domain

## Further Notes

- **Workflow requirements:**
  - Each implementation phase requires passing tests, Ruff formatting, Ruff linting and manual browser verification before it is committed and pushed to GitHub.
  - AI development sessions are documented in `PROMPTS.md` only when a session log is explicitly requested, and earlier entries are never rewritten.
  - The implementation plan must be reviewed and approved before any coding begins.
- **Suggested build order** (to be finalized in the plan): accounts and the base layout, then coaching, training, goals, scheduling with the calendar, and dashboards last, because they read from every feature.
- **Compatibility checks for the setup phase** (from research section 6):
  - that the pinned standalone Tailwind program version works with django-tailwind-cli 4.10.1 on Windows, with the fallback being the version ThoughtTronix uses
  - that the daisyUI classes used in the prototypes compile, and that the corporate theme applies
  - the timeline for the deprecation of the bundled daisyUI program
  - the default compiled CSS location
  - which exact htmx 2.0.x version to pin, and whether it supports the history-restore setting
  - whether to keep the existing packaging stub in the project configuration
- **Prototypes** (`prototypes/calendar.html`, `prototypes/calendar-variants.html`) are throwaway references for layout and behavior only. They must not be copied into production. The approved calendar decision, alternatives and manual verification results are recorded in `prototypes/calendar-decisions.md`.
- **Research resolutions R1–R8** in `research/technical-research.md` are approved and reflected above. They cover: no automatic profile creation, validation before save, duplicate-assignment handling, the SQLite transaction mode, HTMX history safeguards, upload restrictions, the htmx version pin, and the django-tailwind-cli version.

---

## Scope changes

The requirements above are unchanged from the approved version. This section
records what changed during the project, why, and where the evidence is. Prompt
numbers refer to `PROMPTS.md`. It also says how each change was found, keeping
**manual browser verification** (checks the project owner did by hand) apart
from **automated checks** (tests, scripts and Claude's own headless-browser
previews).

### 1. Corrected Tailwind and htmx stack (before this PRD was approved)

- **Original decision:** the first version of the research recommended
  `django-tailwind` (timonweb) in npm mode, and that was approved.
- **Change:** `django-tailwind-cli==4.10.1` with the pinned standalone
  Tailwind-plus-daisyUI program and no Node or npm, `django>=6.1,<6.2`, and
  htmx 2.0.x stored locally with direct header checks and no `django-htmx`.
- **Why:** to follow the setup already proven in the coursework (ThoughtTronix)
  and to avoid a Node toolchain on Windows.
- **How it was found:** a read-only review of the coursework project's setup
  (prompt 17), not browser testing.
- **Evidence:** `research/technical-research.md` Revision 1; PROMPTS.md entry
  "Stack correction, project skills, calendar UI decision and PRD" (prompts
  17–19). This PRD was written after the correction, so its Platform and
  tooling section already reflects it. Commit `9b42d66`.

### 2. Navigation layout and demo-readiness review moved into Phase 10

- **Original plan:** neither item was part of a phase.
- **Change:** `plans/teamtrack.md` Phase 10 gained two items:
  - rework the navigation and page layouts for desktop (1280 px and 1024 px),
    tablet and phone widths
  - review the manually created test data in the development database with the
    project owner before any demonstration
- **Why and how they were found:**
  - **Navigation wrapping** was first noticed by Claude in a **headless-browser
    preview** during Phase 6, after the Goals link was added: the menu wrapped
    to two lines at about 1280 px and three at about 1024 px. It was recorded as
    a known limitation, not found in the owner's manual checks.
  - **The demo-readiness review** followed the owner's **manual Phase 6 browser
    testing**, which left placeholder progress notes on goal #13 (prompt 84),
    and earlier test records from other phases.
- **Approval:** prompt 85 (plan updated in commit `9c40916`).
- **Outcome in Phase 10:** the navigation became a horizontal menu at 1280 px
  and wider with a "Menu" dropdown below, plus an account menu; the owner
  checked it at 1280, 1024, about 768 and about 390 px (manual check 7). The
  review led to a fresh demo database after a verified backup (decision 4b
  below). Commit `844dd95`.

### 3. Deactivation permanently ends existing sign-ins (Phase 8)

- **Original requirement (Accounts and authorization, Deactivation):** an
  inactive employee can't sign in. Django's default backend also refuses an
  inactive user on every request, so an existing session stops working while
  the account is inactive.
- **Gap:** after a later **reactivation**, an old browser sign-in from before
  the deactivation worked again.
- **How it was found:** **automated verification**, not the owner's manual
  checks. The owner required this case to be checked and reported rather than
  assumed (prompt 100). Claude's test probe showed the old sign-in coming back
  and reported it without fixing it silently.
- **Change:** approved as an **additional security requirement beyond this PRD**
  (prompt 101): supervisor and administrator deactivation delete every
  unexpired sign-in session belonging to that employee, in the same transaction
  as the future-session cleanup. Transfers, unrelated admin edits and
  reactivation end no sign-ins, and reactivation needs a fresh sign-in.
- **Evidence:** prompts 100–103; `end_user_sessions()` and `end_access()` in
  `accounts/services.py`; `accounts/tests/test_session_invalidation.py` and
  `test_an_existing_sign_in_stays_ended_after_reactivation` in
  `accounts/tests/test_admin_deactivation.py`. Commit `2f37cc1`.
- **Verification limit:** ending sign-ins in two separate browsers was **not
  manually verified**. In the owner's browser testing, switching between Django
  admin and TeamTrack in one browser replaced the shared sign-in (prompt 103).
  This behavior is covered by automated tests only.
- **Known limitation:** finding the sessions reads every unexpired session row,
  which is fine at TeamTrack's size but wouldn't scale to a large deployment.

### 4. Phase 10 decisions

Approved in prompt 114, before implementation. Commit `844dd95`.

- **a. Pending attendance counts only active attendees** (decision 2). This PRD says a
  session needs attention while "at least one attendee" is still Pending. A
  deactivated attendee's Pending status no longer counts on Needs Attention,
  the `/sessions/?show=needs_attendance` filter or the "Record attendance"
  badge. *Why:* the PRD also says deactivated employees drop off dashboards and
  Needs Attention. Attendance rows are kept and can still be recorded from the
  session page. *Evidence:* `TrainingSession.objects.needing_attendance()` in
  `scheduling/models.py`; `dashboard/tests/test_needs_attention_sessions.py`,
  `scheduling/tests/test_needs_attendance_active_only.py`.
- **b. Fresh demo database** (decision 1, "Option A"). The development database held manual test records
  from Phases 2–8. It was replaced with a newly migrated and seeded database
  after a verified, restorable backup of the database and uploaded files
  (prompts 119–120). The backups and the original files are kept outside the
  repository in `../teamtrack-db-backups/`.
- **c. The coaching list hides deactivated employees by default** (decision 3). `/coaching/`
  gained `employee=<id>` and `inactive=1` filters, like the training and goal
  lists. *Why:* each dashboard count must match its linked list under the same
  scoping, and deactivated employees are left off dashboards. *Evidence:*
  `coaching/views.py`; `coaching/tests/test_list_filters.py`,
  `dashboard/tests/test_counts_match_lists.py`. *Verification limit:* the
  owner saw the filter in the browser, but no deactivated employee in the
  database had coaching records, so hiding and revealing them is covered by
  automated tests only (prompt 119).
