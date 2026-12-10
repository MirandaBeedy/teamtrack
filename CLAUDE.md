# TeamTrack

Django web app where supervisors manage their team's coaching, training, goals and uptraining sessions, and employees view and act on their own records.

## Stack

- Python 3.14, Django 6.1 (`>=6.1,<6.2`), managed with uv
- SQLite: IMMEDIATE transaction mode, ~20 s lock timeout, no automatic per-request transactions
- Time zone America/Chicago, timezone-aware datetimes
- django-tailwind-cli 4.10.1 with the pinned standalone Tailwind + daisyUI program (corporate theme). No Node or npm
- htmx 2.0.x served as a local static file. No CDN, no django-htmx
- pytest + pytest-django; Ruff for formatting and linting

## Architecture

- Feature-based apps: accounts, coaching, training, goals, scheduling, dashboard
- One-to-one Profile on Django's built-in User. No automatic profile creation on user save
- Access is scoped by relationship through the employee's current supervisor. Out-of-scope records return 404; forbidden actions within scope return 403
- Every permission and business rule is enforced on the server, not only in templates
- Services run full model validation before saving. Transactions wrap only the writes that need them
- Calendar views return htmx partials only when `HX-Request` is present and `HX-History-Restore-Request` is absent, and vary on both headers
- Fictional demo data only

## Commands

- `uv sync`: install dependencies
- `uv run python manage.py tailwind build`: compile `assets/css/tailwind.css`
- `uv run python manage.py tailwind runserver`: dev server plus Tailwind watcher
- `uv run python manage.py seed`: load fictional demo data (create-only, never overwrites)
- `uv run pytest`, `uv run ruff format --check .`, `uv run ruff check .`: the automated gates

## References

- Requirements: `prd/teamtrack.md`
- Implementation plan and phase order: `plans/teamtrack.md`
- Calendar design decisions: `prototypes/calendar-decisions.md` (prototype HTML is reference only, never copied into production)
