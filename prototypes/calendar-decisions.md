# Calendar UI: Design Decision

**Date:** 2026-12-10
**Status:** Approved by the project owner after browser review and manual verification.
**Prototypes:** `prototypes/calendar.html` (original, kept as is) and `prototypes/calendar-variants.html` (variants A, B and C, kept as is). Both are throwaway prototypes and must not be promoted into production code.

---

## Design question

> Which calendar layout lets a supervisor most quickly understand upcoming training, spot busy days, review session details and schedule new sessions?

All three variants used the same 31 fictional sessions (individual and group, busy days, cancelled sessions), the same application shell and the same scheduling rules, so only the layout differed.

## Decision

TeamTrack's calendar has **two views, switched with Agenda and Month tabs**:

### Agenda view (default), based on variant C
- **Agenda list first:** sessions grouped by day, with sticky day headers showing the date, a "Today" badge, a **busy-day indicator** and a per-day "+ Schedule" action (future days only).
- **Expandable session rows:** clicking a row expands it in place to show the full details: type, linked course, time (Central), location, attendees with attendance status, and the actions Record attendance, Edit and Cancel session.
- **Compact month calendar** for date navigation, with previous, Today and next controls. Selecting a date moves the agenda to start there. Per-day dots show session volume, with a distinct busy-day marker.
- **Filters:** All, Individual or Group, plus a **Show cancelled** toggle.
- **Next 7 days statistics:** active sessions, group, individual, cancelled and busiest day.
- A primary "+ Schedule session" button.

### Month view, based on variant A
- **Full month grid** with previous, next and Today controls.
- Each day cell shows **session times and titles**, an **individual or group indicator** (icon plus color, not color alone) and **visibly cancelled sessions** (crossed out and labeled).
- Busy days overflow to "+N more", which opens that day's full list.
- Clicking a future date opens the new-session form with that date filled in. Clicking a session opens its details.

### Shared
- **Agenda and Month tabs** switch between the views.
- **Both views use the same session data and the same scheduling rules.** Neither view has its own rules or data.
- daisyUI **corporate** theme with the existing application sidebar.

## Alternatives considered

| Variant | Description | Outcome |
|---|---|---|
| **A**: month grid plus upcoming-week tab | The original prototype. Familiar calendar with titles in each cell; separate 7-day list. | **Kept as the Month view.** Its upcoming-week tab is **replaced by the Agenda view**. |
| **B**: month grid (dots) plus selected-day agenda plus details panel | Choose a day in the grid; the side panel shows that day's agenda and the selected session's details. | **Not selected.** It was the initial favorite, but it only shows one day at a time, and the grid cells show dots and counts instead of session information. |
| **C**: agenda first plus compact month navigator | A multi-day agenda with expandable rows, filters and 7-day statistics; a small calendar for jumping between dates. | **Selected as the default Agenda view.** |

## Reasoning

- **C won** because its agenda-first layout gives **more useful session information at a glance** (times, titles, type, attendees and location across several days) while its **compact monthly calendar** still allows fast date navigation.
- B was the initial preference. C was chosen because B shows only one day's sessions at a time.
- **A's full month grid was kept as a second view.** A whole-month overview with session titles, times, type indicators and visible cancellations is still valuable for planning, even though it's not the best default for day-to-day work.
- The upcoming-week tab from the original design is no longer needed, because the Agenda view and its 7-day statistics cover that purpose with more detail.

## Manual verification (browser, performed by the project owner)

All tested prototype behaviors worked as expected:

| # | Behavior | Result |
|---|---|---|
| 1 | Date selection on the calendar, and expanded session details | Pass |
| 2 | Attendee information shown in session details | Pass |
| 3 | Attendance can't be recorded for future sessions | Pass |
| 4 | The Record attendance and Edit buttons show their intended prototype placeholders | Pass |
| 5 | Cancelling a session keeps it in history and prevents attendance recording | Pass |
| 6 | Overlapping sessions for the same employee are rejected | Pass |
| 7 | A valid session is created successfully | Pass |
| 8 | Individual and Group filters | Pass |
| 9 | Showing and hiding cancelled sessions | Pass |
| 10 | A cancelled group session leaves the active group list and reappears when Show cancelled is on | Pass |

**Not covered by the prototype (production requirements):** the real **attendance recording form** and the real **session edit form**. In the prototype these are placeholders only.

## Approved business rules carried into both views (unchanged)

- Supervisors see only sessions they own. Employees see only sessions they're assigned to, read-only.
- One attendee makes an individual session; several make a group session. An employee can't be added to the same session twice.
- End time must be after start time. No scheduling in the past.
- An employee can't be in overlapping active (non-cancelled) sessions. Back-to-back sessions are allowed.
- Cancelling keeps the session for history. It stays visible, crossed out and labeled, and attendance can't be recorded on it.
- Attendance (Pending, Attended, Absent, Excused) can only be recorded **after the session ends**.
- A session can optionally link to a course without completing any training assignment.
- Times are in America/Chicago. No recurring sessions.
- The calendar shows uptraining sessions only. Training deadlines and goal target dates belong on the dashboard.

## Implementation notes (for the PRD and plan; not decisions yet)

- Two URL-addressable views, each returning a full page without HTMX headers and a partial with them, following the HTMX approach in research section 5 (`Vary: HX-Request, HX-History-Restore-Request`). For example: `/calendar/` (Agenda, default) and `/calendar/month/<year>/<month>/`.
- Keep the agenda start date, type filter and Show cancelled toggle in **query parameters**, so Back, refresh and bookmarks restore the same view.
- Employees get the same two views limited to their own sessions, with no scheduling, cancel or attendance actions.

## Open questions for the PRD

1. **Agenda range:** the prototype shows **14 days** from the selected date, while the 7-day statistics and the dashboard use the approved **7-day window**. Confirm 14 days, or match 7.
2. **Busy-day threshold:** the prototype treats **3 or more active sessions** as busy. Confirm, or make it a setting.
3. **Expanded details in production:** render the details inside the agenda response, or fetch them with HTMX when a row is expanded.
