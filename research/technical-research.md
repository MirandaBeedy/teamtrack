# TeamTrack: Technical Research

**Date:** 2026-12-10
**Status:** Research only. No implementation.
**Environment checked locally:** Python 3.14.7, Django 6.1.4, SQLite 3.50.4, uv 0.12.7, Windows 11. Node 24 and npm are installed, but **TeamTrack doesn't use them** (see Revision 1).

Sources are the official docs, fetched 2026-12-10. Statements marked **[unverified]** come from general knowledge and were not confirmed on a page read for this research. Check them during implementation.

### Revision 1 (2026-12-10): corrected Tailwind and HTMX stack

**What changed:** The first version of this document recommended **`django-tailwind`** (timonweb) for Tailwind, and the npm mode was then approved. That rested on a wrong assumption about which package the ThoughtTronix coursework project used. Looking at ThoughtTronix's `pyproject.toml`, `config/settings.py`, `assets/css/source.css` and `templates/base.html` (read-only) shows it uses a **different package, `django-tailwind-cli`** (django-commons). That package builds CSS with a standalone program that already includes daisyUI, and **needs no Node or npm**. ThoughtTronix also keeps **htmx 2.0.6 as a local static file** and reads the htmx headers directly, **without `django-htmx`**.

**Why we changed:** to follow the setup already proven in the coursework, and to avoid a Node or npm toolchain on Windows.

**Approved corrected decisions:**
- `django-tailwind-cli==4.10.1`, using ThoughtTronix's standalone Tailwind and daisyUI configuration. No Node or npm dependencies.
- Pinned standalone program version (`TAILWIND_CLI_VERSION`), with compatibility checked during implementation.
- Django stays at 6.1.4 and the dependency becomes `django>=6.1,<6.2`. Python stays at 3.14.7.
- htmx **2.0.x pinned and stored locally**. Direct header checks, **no `django-htmx`**. The R5 history safeguards stay.
- daisyUI theme: `corporate` for now.
- ThoughtTronix's pytest and Ruff conventions.

Sections 5 and 6, the risk table and the decision list below have been updated. Everything else in this document is unchanged.

---

## Summary: risks that could break planned workflows

| # | Risk | Impact if ignored | Fix |
|---|------|-------------------|-----|
| R1 | **A required `employee_id` conflicts with auto-creating Profiles in a `post_save` signal.** A signal can't make up a unique employee ID. | `createsuperuser` and plain `User.objects.create()` would crash or create invalid Profiles. | Don't use a signal. Create User and Profile together in one atomic service (the onboarding form plus an admin inline). Users without a Profile get a 403 in the app, as already decided. |
| R2 | **`save()` doesn't run `clean()` or `full_clean()`.** | Seed data, shell scripts and services can save invalid Profiles or records that skip the rules. | Every service and the demo-data command calls `full_clean()` before `save()`. Back the important rules with DB constraints. |
| R3 | **ModelForms skip a constraint when one of its fields isn't on the form.** | The bulk-assign form, which chooses employees and a course outside a ModelForm, never runs the duplicate-assignment check. The DB then raises `IntegrityError`, giving a 500 error. | Check for existing active assignments in the service, and also catch `IntegrityError` outside `atomic()`. |
| R4 | **`select_for_update()` does nothing on SQLite, and the default DEFERRED transactions get the write lock late.** | Two overlapping session bookings can race. The loser gets "database is locked" instead of a clean validation error. | Set SQLite `"transaction_mode": "IMMEDIATE"` and run the overlap check and the write inside one `atomic()` block. |
| R5 | **htmx sends `HX-Request: true` on history-restore requests by default.** | Pressing Back after a calendar navigation can show a bare fragment with no layout. | The server returns a partial only when `HX-Request` is present **and** `HX-History-Restore-Request` isn't. Add `Vary: HX-Request, HX-History-Restore-Request`, since the response depends on both headers. Every pushed URL returns a full page. Also set `historyRestoreAsHxRequest: false` if the pinned htmx version supports it. *(Revised: header checks instead of django-htmx.)* |
| R6 | **Django sets no file-size limit for uploads, and uploaded HTML or SVG files can run scripts in the browser.** | Very large uploads; script execution through course materials. | Allowlist file extensions, add a size validator, and serve downloads with `as_attachment=True`. |
| R7 | **htmx 4.0 is released but is not npm `latest`, and its request headers changed.** | Mixing htmx 2 docs with htmx 4 code breaks behavior quietly. | Pin **htmx 2.0.x**, stored locally as a static file. |
| R8 | *(Revision 1)* **ThoughtTronix's `django-tailwind-cli` 4.6.2 doesn't declare Django 6.1 support.** | Copying its exact pin onto Django 6.1.4 is unsupported. | Use **4.10.1** (Django 6.1 support began in 4.7.0). Pin the standalone program and test the build during setup. |

None of these blocks the plan. Each needs a specific setting, pattern or test, listed below.

---

## 1. Profile relationships and object-level authorization

**Questions:** How should a linked Profile be built on the built-in User? Does Django have per-record permissions? How do inactive users and login/logout behave?

**Findings**
- Django's recommended way to add non-auth data to the built-in User is a `OneToOneField` "profile" model. Profiles "aren't auto created when a user is created, but a post_save could be used". Related models cost "additional queries or joins". [customizing]
- To edit Profile alongside User in admin, use a `StackedInline` on a `UserAdmin` subclass and register `User` again. [customizing]
- Django has **no object-level permission implementation**. `ModelBackend` returns an empty set when `obj` is passed, so `has_perm(..., obj)` is `False`. An active superuser always gets `True`. [customizing], [auth ref]
- The default `ModelBackend` refuses to authenticate users with `is_active=False`. `AllowAllUsersModelBackend` is not the default. [auth ref]
- `LoginView` redirects to `next`, or to `LOGIN_REDIRECT_URL` (default `/accounts/profile/`). `LogoutView` logs out on POST. [auth default] **[unverified]:** a GET to logout is rejected in Django 5.0 and later.
- `PasswordChangeView` keeps the user logged in by updating the session hash. Other password changes log out all of that user's sessions. A custom view must call `update_session_auth_hash`. [auth default]
- `full_clean()` runs `clean_fields`, `clean`, `validate_unique` and `validate_constraints`. **`save()` doesn't call it.** [instances]
- `limit_choices_to` affects ModelForm and admin choices only. Nothing in the docs says the database enforces it. [fields, from a summary]
- `on_delete=PROTECT` raises `ProtectedError`, a subclass of `IntegrityError`. [fields, from a summary]

**Alternatives considered**
- *django-guardian or django-rules* (object-permission libraries): more than we need. Our rules depend on relationships, which queryset filtering expresses directly.
- *Django model permissions or Groups*: rejected in the design interview. They cover action types, not which rows a user can reach.

**Limitations:** Django provides no row-level security. Each view must apply the scoping, which makes the scoping tests mandatory.

**Recommendation**
- `Profile(user=OneToOneField(User, on_delete=CASCADE, related_name="profile"))`, with `role` and a `supervisor` field (`ForeignKey(User, null=True, on_delete=PROTECT, limit_choices_to={"profile__role": "supervisor"}, related_name="direct_reports")`).
- **No auto-create signal** (R1). A service, `create_employee(supervisor, ...)`, creates the User and Profile inside `atomic()` and calls `full_clean()`. Admin uses a Profile inline.
- Put the role and supervisor rules in `Profile.clean()`, and call `full_clean()` in every service (R2).
- Scope access through querysets: `scoped_employees(user)` and similar helpers in `accounts`, used by every view. Records outside a user's scope return **404**. Forbidden actions on in-scope records return **403**. A missing or invalid Profile returns 403 through a single mixin or decorator.
- Don't rely on `has_perm` for records. Superusers use the admin, and a superuser without a Profile gets a 403 in the app.
- Deactivating a user sets `is_active=False`, and the default backend blocks future logins. **[unverified]:** `ModelBackend.get_user()` also drops existing sessions of inactive users. Write a test that a deactivated employee's next request fails authentication.
- Forced password change goes through `PasswordChangeView` (subclassed), so the session stays valid.

---

## 2. Conditional UniqueConstraint for active training assignments

**Question:** Can the database prevent two *active* assignments of the same course for one employee, and how does that interact with forms?

**Findings**
- `UniqueConstraint(fields=[...], condition=Q(...), name=...)` creates a partial unique index. [constraints]
- **SQLite supports partial unique indexes** (since 3.8.0; we have 3.50.4). The WHERE clause can't contain subqueries, other tables, non-deterministic functions or bound parameters. MySQL and MariaDB ignore `condition`, and Oracle doesn't support partial indexes. [indexes], [sqlite partial index]
- `full_clean()` and ModelForm validation run `validate_constraints()`. **If a field the constraint needs is excluded from the form, Django skips the constraint without any message.** [instances], [modelforms], [constraints]
- `violation_error_message` and `violation_error_code` change the `ValidationError` shown to users. They don't affect the database error. [constraints]
- `CheckConstraint` takes `condition=` in 6.1. [constraints] **[unverified]:** `check=` was removed in Django 6.0.
- A race between check and insert ends in `IntegrityError`. Catch it **outside** `atomic()`. Catching inside causes a `TransactionManagementError`. [transactions]

**Alternatives considered:** A Python-only check (racy, and bypassed by scripts), or a status column with a plain unique constraint (doesn't allow multiple *completed* assignments of the same course).

**Limitations:** This won't port to MySQL. That's acceptable because SQLite is the target.

**Recommendation**
```python
UniqueConstraint(
    fields=["employee", "course"],
    condition=Q(completed_at__isnull=True),
    name="uniq_active_assignment",
    violation_error_message="This employee already has an active assignment for this course.",
)
CheckConstraint(condition=Q(percent__gte=0, percent__lte=100) | Q(percent__isnull=True), name="progress_percent_0_100")
```
- **Bulk assign:** in one `atomic()` block, skip employees who already have an active assignment and report them ("3 assigned, 1 skipped: already active"). Also catch `IntegrityError` around the block (R3).
- **Reopen:** run `full_clean()` before saving so a reopen that would create a duplicate active assignment shows a clear message.
- Tests: duplicate active assignment rejected; completed plus new active allowed; reopening into a duplicate rejected; the database itself rejects a raw duplicate insert.

---

## 3. Session overlap validation and transactions on SQLite

**Question:** How do we stop two sessions for one employee from overlapping when SQLite has no exclusion constraints and no row locks?

**Findings**
- `select_for_update()` **does nothing on SQLite**. [databases], [querysets], both from summaries
- Django's SQLite `OPTIONS` accepts `"transaction_mode"` with the values `DEFERRED` (default), `IMMEDIATE` and `EXCLUSIVE`. The docs recommend `IMMEDIATE` so that transactions wait up to `timeout` instead of failing straight away with "database is locked". [databases, from a summary] **[unverified]:** this option was added in Django 5.1.
- In SQLite, a DEFERRED transaction gets the write lock **only at its first write**, so two connections can both pass a SELECT check. An IMMEDIATE transaction takes the write lock at `BEGIN`, so concurrent writers run one at a time. [sqlite transactions]
- The docs give `"timeout": 20` as an example, and say transactions should be short. **[unverified]:** the Python sqlite3 default timeout is 5 seconds.
- `transaction.atomic` commits on success and rolls back on any exception. Nested blocks use savepoints. [transactions]

**Alternatives considered**
- *A DB constraint:* SQLite has no exclusion constraints (a PostgreSQL feature). A trigger is possible but hard to test and maintain.
- *Moving to PostgreSQL:* more robust, but out of scope for the course setup.
- *`ATOMIC_REQUESTS=True`:* combined with IMMEDIATE, every request would take the write lock, including read-only page loads. Not worth it.

**Limitations:** pytest-django tests run on one connection, so they can't truly reproduce the race. Tests cover the rule logic. The IMMEDIATE setting covers concurrency, and we accept it based on the docs.

**Recommendation**
```python
DATABASES["default"]["OPTIONS"] = {"transaction_mode": "IMMEDIATE", "timeout": 20}
```
- One service, `scheduling.services.check_attendee_conflicts(...)`, called **inside** `atomic()` together with the write. Overlap test: `other.start < new.end and other.end > new.start` (back-to-back allowed), excluding cancelled sessions and the session being edited.
- It runs on: create, reschedule (time change), and add attendee. Each employee in conflict gets their own form error.
- `end > start` is checked in both `clean()` and a `CheckConstraint`. `UniqueConstraint(session, employee)` sits on the attendee model.
- Use timezone-aware datetimes everywhere (`USE_TZ=True`, `TIME_ZONE="America/Chicago"`). The setting is currently `UTC` and has to change.

---

## 4. Protected file downloads with FileResponse

**Question:** How do we serve training materials only to logged-in users with a valid Profile?

**Findings**
- `FileResponse(open_file, as_attachment=False, filename="")` guesses `Content-Type` and `Content-Length`, sets `Content-Disposition` (`attachment` when `as_attachment=True`), and **closes the file itself**, so don't open it with a context manager. [request-response, from a summary]
- **Django never serves MEDIA files by itself.** They're only reachable if `static(settings.MEDIA_URL, ...)` is added to the URLs, and that only works in DEBUG. [static files howto]
- A field can use its own `FileSystemStorage(location=...)`. `location` defaults to `MEDIA_ROOT` and `base_url` to `MEDIA_URL`. A callable storage is allowed. [files], [storage]
- Security guidance: allowlist extensions; an HTML file can pass as an image; serve user content from a separate domain; the web server should limit upload size; "no bulletproof technical solution exists at the framework level". [security]
- **Django has no default file-size limit.** `DATA_UPLOAD_MAX_MEMORY_SIZE` (2.5 MB) doesn't apply to file parts. `FILE_UPLOAD_MAX_MEMORY_SIZE` only decides when an upload is written to disk instead of kept in memory. `DATA_UPLOAD_MAX_NUMBER_FILES` defaults to 100. [settings], [security]

**Alternatives considered**
- *X-Sendfile or X-Accel-Redirect:* efficient for production, but there's no production web server in scope.
- *Public MEDIA URL with obscure filenames:* rejected. That's security by obscurity.

**Limitations:** `FileResponse` streams through Python, which is fine at coursework scale. A separate-domain setup is out of scope, so forcing downloads as attachments is the main defense against script execution.

**Recommendation**
- `protected_storage = FileSystemStorage(location=BASE_DIR / "protected_media")`. Never add a `static()` route for it, and never render `.url`. Add `protected_media/` to `.gitignore`.
- `course_material_download(request, pk)`: logged in **and** has a valid Profile (otherwise 403), then `FileResponse(course.material.open("rb"), as_attachment=True, filename=<original name>)`.
- Validators: extension allowlist (`pdf, docx, pptx, xlsx, txt, png, jpg, jpeg`; **no** `html, htm, svg`), plus a size limit (proposed 10 MB) enforced in a field validator.
- Keep `SecurityMiddleware` (it sends `X-Content-Type-Options: nosniff` by default). **[unverified]**
- Tests: anonymous user redirected to login; user without a Profile gets 403; valid user gets 200 with `attachment`; the files folder isn't reachable by URL; a disallowed extension or oversize file is rejected.

---

## 5. HTMX partial rendering and browser history

**Questions:** How do calendar navigation and the calendar/list switch avoid full page reloads while keeping Back, refresh and bookmarks working?

**Findings**
- **Versions:** htmx **4.0 was released 2026-08-28** but is not npm `latest` (planned for 2027). The docs still say "the latest version of htmx is 2.x", with 2.0.11 in the install snippet. htmx 4 changes request headers (`HX-Source`, `HX-Request-Type`, a new `HX-Target` format). [htmx home], [htmx docs], [django-htmx changelog]
- `hx-push-url="true"` saves a DOM snapshot in localStorage. Back restores from that cache (`historyCacheSize` default 10). **On a cache miss, htmx sends a request with `HX-History-Restore-Request: true` and expects a full page.** "If you push a URL into the history, you **must** be able to navigate to that URL and get a full page back." [htmx docs], [hx-push-url]
- **By default, history-restore requests also send `HX-Request: true`** (`historyRestoreAsHxRequest=true`). The docs say this "should always be disabled when using HX-Request header to optionally return partial responses." [htmx reference]
- Caching: a server that returns a fragment when `HX-Request: true` "need[s] to add `Vary: HX-Request`". [htmx docs, Caching]
- **django-htmx 1.29.0** supports Django 5.2–6.1 and Python 3.11–3.15. It provides `request.htmx` (true when `HX-Request` is set) and `request.htmx.history_restore_request`, and a `{% htmx_script %}` tag. It **doesn't add `Vary` for you**; the docs recommend `@vary_on_headers("HX-Request")`. [django-htmx install, middleware, http]

**Alternatives considered:**
- htmx 4: newest, but not npm `latest`, and its docs live on a separate site, so it's risky for a beginner.
- No HTMX: plain links work, but conflict with the decision to use HTMX.
- *(Revision 1)* `django-htmx`: it provides `request.htmx.history_restore_request`, but adds a dependency, and its `{% htmx_script %}` may bundle an htmx 4 beta. ThoughtTronix shows that direct header checks are enough. **Rejected in favor of direct header checks.**

**Limitations:**
- **[unverified]:** the htmx 2.0.x release that added the `historyRestoreAsHxRequest` config option. The server-side header check below works on every 2.x release, so the config option is only a secondary safeguard.
- **[unverified]:** that 2.0.11, the version in the htmx docs' install snippet, is the latest 2.0.x release. ThoughtTronix uses 2.0.6.

**Recommendation** *(revised in Revision 1)*
- **htmx 2.0.x pinned and stored locally** at `static/js/htmx.min.js`, the same pattern as ThoughtTronix. Load it with `{% static %}`. No CDN and no `django-htmx`. Choose the exact 2.0.x version during setup: the newest 2.0.x that's at least two weeks old, recorded in a template comment as ThoughtTronix does.
- A small helper in `accounts` (or a shared `core/htmx.py`):
  ```python
  def wants_partial(request):
      return (request.headers.get("HX-Request") == "true"
              and request.headers.get("HX-History-Restore-Request") != "true")
  ```
- Calendar views: decorate with Django's built-in `@vary_on_headers("HX-Request", "HX-History-Restore-Request")` (`django.views.decorators.vary`). The response depends on **both** headers, so both must appear in `Vary`. Otherwise a cache could serve a history-restore full page and a normal partial interchangeably. Return the partial only when `wants_partial(request)`, and the full page otherwise. The same rule applies to any other view that branches on these headers.
- Global config, *if the pinned version supports it*: `<meta name="htmx-config" content='{"historyRestoreAsHxRequest": false}'>`.
- URLs *(updated 2026-12-10 after the calendar UI decision in `prototypes/calendar-decisions.md`; the upcoming-week list was replaced by an Agenda view)*: `/calendar/` (Agenda, default; start date and filters in query parameters) and `/calendar/month/<year>/<month>/`. Navigation links use `hx-get`, `hx-target="#calendar"` and `hx-push-url="true"`. Each link also has a normal `href` so it works without JavaScript.
- CSRF for HTMX POSTs: `hx-headers='{"x-csrftoken": "{{ csrf_token }}"}'` on `<body>`.
- Month grid: build the weeks with `calendar.Calendar(firstweekday=6).monthdatescalendar()`. Query sessions with aware local midnight bounds, and group them by `localtime(start).date()` so late-evening sessions land on the right day.
- Tests (pytest-django, `client.get(url, headers={"HX-Request": "true"})`, as in ThoughtTronix's tests): the same URL returns a full page without the header and a partial with it; a request with both `HX-Request` and `HX-History-Restore-Request` returns a full page; **every response from these views (full page, partial and history restore) has a `Vary` header containing both `HX-Request` and `HX-History-Restore-Request`** (test with Django's `django.utils.cache.has_vary_header(response, "HX-Request")` and `has_vary_header(response, "HX-History-Restore-Request")`, not an exact string match, because the header order and other `Vary` values such as `Cookie` can differ); employees see only their own sessions.

---

## 6. Tailwind and daisyUI integration (revised in Revision 1)

**Question:** Which Tailwind integration matches the coursework setup, and does it work with Django 6.1.4, Python 3.14.7 and Windows **without Node**?

**What ThoughtTronix actually uses** (read-only look at `C:\Users\Randa.2\CIDM3312\thoughttronix-store`)
- `pyproject.toml`: `django-tailwind-cli==4.6.2`, with `django>=6.0,<6.1`.
- `config/settings.py`: `"django_tailwind_cli"` in `INSTALLED_APPS`; `TAILWIND_CLI_USE_DAISY_UI = True`; `TAILWIND_CLI_VERSION = "2.9.2"` (commented as a pinned standalone build that includes Tailwind and daisyUI); `TAILWIND_CLI_SRC_CSS = "assets/css/source.css"`; `STATICFILES_DIRS = [BASE_DIR / "assets"]`.
- `assets/css/source.css`: `@import "tailwindcss";` then `@plugin "daisyui" { themes: night --default; }`.
- `templates/base.html`: `{% load static tailwind_cli %}`, `{% tailwind_css %}`, `data-theme="night"`.
- Compiled output is at `assets/css/tailwind.css` (header: Tailwind v4.3.2). It's gitignored, along with the downloaded program in `.django_tailwind_cli/`.
- Commands (per its CLAUDE.md and README): `uv run python manage.py tailwind runserver` (dev server plus watcher) and `tailwind build`.

**Findings on compatibility**
- **PyPI** (JSON API, checked 2026-12-10): the latest release is `django-tailwind-cli` **4.10.1** (2026-12-02), with `Requires-Python >=3.10`. Its classifiers list **Django 4.2, 5.2, 6.0, 6.1** and **Python 3.10–3.15**. Version **4.6.2** (2026-05-14) lists Django only up to **6.0**. [PyPI]
- **Changelog:** Django 6.1 support was added in **4.7.0** (2026-08-15). In **4.10.0**, the bundled Tailwind-plus-daisyUI program (tailwind-cli-extra) "stays the default for now" but is **deprecated** as the daisyUI source, in favor of `TAILWIND_CLI_DAISY_UI_SOURCE = "plugin"` (the official Tailwind program plus downloaded `daisyui.mjs`). `tailwind runserver` uses `runserver_plus` only when `django_extensions` is installed, so django-extensions isn't required. The tag is `{% tailwind_css %}`. [changelog]
- **tailwind-cli-extra releases:** the latest is **v2.10.35** (Nov 2026), which includes **Tailwind 4.3.4 and daisyUI 5.7.50**. v2.10.34 includes Tailwind 4.3.3 and daisyUI 5.7.50. v2.9.2 (ThoughtTronix's pin) wasn't on the release page we read. [tailwind-cli-extra]

**Alternatives considered**
- `django-tailwind` npm mode *(the original choice, now replaced)*: works with Node 24, but needs Node, `node_modules`, `NPM_BIN_PATH = "npm.cmd"`, a generated `theme` app and `django-browser-reload`, and doesn't match the coursework.
- `django-tailwind-cli` with `TAILWIND_CLI_DAISY_UI_SOURCE = "plugin"`: the future-proof path, but differs from ThoughtTronix. Hold it as the migration path if the bundled program is removed.
- Copying ThoughtTronix's exact `4.6.2` pin: rejected because it doesn't declare Django 6.1 support (R8).

**Recommendation** *(approved)*
- `pyproject.toml`: `"django>=6.1,<6.2"` and `"django-tailwind-cli==4.10.1"`. No Node or npm dependencies.
- `settings.py`, following ThoughtTronix:
  ```python
  INSTALLED_APPS += ["django_tailwind_cli"]
  STATICFILES_DIRS = [BASE_DIR / "assets"]
  TAILWIND_CLI_USE_DAISY_UI = True
  TAILWIND_CLI_VERSION = "2.10.35"   # proposed pin; confirm at setup (see open questions)
  TAILWIND_CLI_SRC_CSS = "assets/css/source.css"
  ```
- `assets/css/source.css`: `@import "tailwindcss";` then `@plugin "daisyui" { themes: corporate --default; }`. Set `data-theme="corporate"` in `base.html`.
- `.gitignore`: `.django_tailwind_cli/`, `assets/css/tailwind.css` (as in ThoughtTronix), plus `protected_media/` (section 4).
- Dev: `uv run python manage.py tailwind runserver`. Build: `uv run python manage.py tailwind build`.
- **pytest and Ruff conventions from ThoughtTronix:**
  ```toml
  [tool.pytest.ini_options]
  DJANGO_SETTINGS_MODULE = "config.settings"
  python_files = ["tests.py", "test_*.py"]

  [tool.ruff]
  line-length = 88
  extend-exclude = ["**/migrations/*"]

  [tool.ruff.lint]
  extend-select = ["I", "DJ", "UP", "B"]
  ```

**Open compatibility questions, to check during implementation (setup phase)**
1. **Program pin:** does `django-tailwind-cli` 4.10.1 download and run `TAILWIND_CLI_VERSION = "2.10.35"` on Windows? Fallback: ThoughtTronix's proven `"2.9.2"` (Tailwind 4.3.2), if 4.10.1 still accepts it. Check: `tailwind build` exits 0 and produces `assets/css/tailwind.css`.
2. **daisyUI 5.7.50 vs. the prototype's 5.8.1:** check that the daisyUI classes the prototype uses (`tabs-box`, `badge-soft`, `alert-soft`, `fieldset`, `fieldset-legend`, `menu-active`, `join`, `toast`) appear in the compiled CSS, and that the `corporate` theme is applied.
3. **Deprecation:** confirm in the 4.10.x docs what the deprecation of tailwind-cli-extra means and when it will be removed. If removal is close, switch to `TAILWIND_CLI_DAISY_UI_SOURCE = "plugin"` and record that as a new decision.
4. **Default output path:** ThoughtTronix doesn't set a dist path, yet the output appears at `assets/css/tailwind.css`. That's observed behavior; the docs weren't confirmed (the docs site failed to load). Confirm that 4.10.1 gives the same result.
5. **htmx:** pick the exact 2.0.x version, and check whether it supports `historyRestoreAsHxRequest` (section 5).
6. **Project layout:** TeamTrack's `pyproject.toml` has a `uv_build` build-system and a `src/teamtrack` package, but ThoughtTronix has neither. They're harmless, but decide at setup whether to keep them.

---

## 6a. *(Superseded by Revision 1)* Original research: django-tailwind and daisyUI with this environment

*Kept for the record. This was the basis of the original (now replaced) choice.*

**Question:** Does django-tailwind with daisyUI work with Django 6.1, Python 3.14, Windows and Node 24?

**Findings**
- **django-tailwind 4.6.0** (2026-10-13): "Supported versions are now Django 5.2 LTS, 6.0, and 6.1". PyPI lists Python 3.11–3.14. **It's compatible.** [PyPI], [changelog]
- `tailwind init` offers `--tailwind-version 4s` (standalone binary, **no Node**), `4` (npm-based, **Node 22 or newer**) and `3` (deprecated). `--include-daisy-ui` adds daisyUI. "Use v4 for new projects." In standalone mode, daisyUI is the only supported plugin. [django-tailwind docs]
- `NPM_BIN_PATH` is only needed in npm mode. On Windows the docs list `"npm.cmd"` or the full path. [settings]
- daisyUI is at **v5** (docs show 5.8.3) and is enabled with `@import "tailwindcss";` followed by `@plugin "daisyui";`. [daisyUI install]
- Extras: `django-tailwind[cookiecutter,honcho,reload]`. `reload` installs `django-browser-reload`, which `tailwind init` needs. Set up its middleware and URLs only when DEBUG is on. Commands: `tailwind install`, `start`, `dev`, `build`. [installation]

**Alternatives considered:** npm-based v4. It works here (Node 24 meets the 22+ requirement) and supports any Tailwind plugin, but adds `node_modules`, a `package-lock.json`, and the `npm.cmd` path issue on Windows.

**Limitations:** **[unverified]:** the production build and `collectstatic` steps (the usage page wasn't read). The standalone binary downloads during `tailwind install`, so that step needs internet.

**Recommendation**
- `uv add "django-tailwind[cookiecutter,honcho,reload]"`, then `python manage.py tailwind init --app-name theme --tailwind-version 4s --include-daisy-ui`.
- Choose **standalone mode (`4s`)** unless your earlier coursework used npm mode and you want to match it exactly. Standalone mode needs no Node, has no `npm.cmd` problem, and fully supports daisyUI. If you choose npm mode, set `NPM_BIN_PATH = "npm.cmd"`.
- Commit the generated `theme` app source. Decide during setup whether to commit the built `styles.css` or rebuild it with `tailwind build`.

---

## Decisions for the PRD (new or refined by this research)

1. **No Profile auto-create signal.** Create User and Profile together in a service or admin inline. *(Replaces the signal suggestion from the interview.)*
2. Every service calls `full_clean()`. Data rules are also backed by DB constraints.
3. SQLite: `transaction_mode="IMMEDIATE"`, `timeout=20`, no `ATOMIC_REQUESTS`.
4. Bulk assign pre-filters existing active assignments and reports skipped employees.
5. Protected files: separate storage outside MEDIA, extension allowlist (no HTML or SVG), 10 MB limit, `as_attachment=True`.
6. *(Revised)* htmx **2.0.x stored locally**, direct header checks (`HX-Request` and `HX-History-Restore-Request`), `Vary: HX-Request, HX-History-Restore-Request` on every view that branches on them, and `historyRestoreAsHxRequest: false` if supported. **No django-htmx.**
7. *(Revised)* **`django-tailwind-cli==4.10.1`** with ThoughtTronix's standalone Tailwind and daisyUI configuration, a pinned `TAILWIND_CLI_VERSION`, and **no Node or npm**. *(This replaces "django-tailwind 4.6": standalone mode was first recommended, then npm mode was approved, and both are now replaced.)*
8. `TIME_ZONE = "America/Chicago"`.
9. *(New)* `django>=6.1,<6.2` (stays at 6.1.4), Python 3.14.7.
10. *(New)* daisyUI theme `corporate` for now.
11. *(New)* pytest and Ruff settings in `pyproject.toml`, copied from ThoughtTronix.

**Open items:** the compatibility questions at the end of section 6, all to check in the setup phase.

---

## Sources

- [customizing] https://docs.djangoproject.com/en/6.1/topics/auth/customizing/
- [auth ref] https://docs.djangoproject.com/en/6.1/ref/contrib/auth/
- [auth default] https://docs.djangoproject.com/en/6.1/topics/auth/default/
- [fields] https://docs.djangoproject.com/en/6.1/ref/models/fields/
- [instances] https://docs.djangoproject.com/en/6.1/ref/models/instances/
- [constraints] https://docs.djangoproject.com/en/6.1/ref/models/constraints/
- [indexes] https://docs.djangoproject.com/en/6.1/ref/models/indexes/
- [modelforms] https://docs.djangoproject.com/en/6.1/topics/forms/modelforms/
- [databases] https://docs.djangoproject.com/en/6.1/ref/databases/
- [transactions] https://docs.djangoproject.com/en/6.1/topics/db/transactions/
- [querysets] https://docs.djangoproject.com/en/6.1/ref/models/querysets/
- [request-response] https://docs.djangoproject.com/en/6.1/ref/request-response/
- [files] https://docs.djangoproject.com/en/6.1/topics/files/
- [storage] https://docs.djangoproject.com/en/6.1/ref/files/storage/
- [static files howto] https://docs.djangoproject.com/en/6.1/howto/static-files/
- [settings] https://docs.djangoproject.com/en/6.1/ref/settings/
- [security] https://docs.djangoproject.com/en/6.1/topics/security/
- [sqlite partial index] https://www.sqlite.org/partialindex.html
- [sqlite transactions] https://www.sqlite.org/lang_transaction.html
- [htmx home] https://htmx.org/
- [htmx docs] https://htmx.org/docs/
- [hx-push-url] https://htmx.org/attributes/hx-push-url/
- [htmx reference] https://htmx.org/reference/
- [django-htmx] https://django-htmx.readthedocs.io/en/latest/ (installation, middleware, http, changelog pages). Considered, then rejected in Revision 1
- [PyPI] (django-tailwind-cli) https://pypi.org/pypi/django-tailwind-cli/json and https://pypi.org/pypi/django-tailwind-cli/4.6.2/json
- [changelog] (django-tailwind-cli) https://github.com/django-commons/django-tailwind-cli/blob/main/CHANGELOG.md
- [tailwind-cli-extra] https://github.com/dobicinaitis/tailwind-cli-extra/releases
- ThoughtTronix project (local, read-only): `pyproject.toml`, `config/settings.py`, `assets/css/source.css`, `templates/base.html`, `.gitignore`, `CLAUDE.md`, `README.md`
- *Not reachable on 2026-12-10:* https://django-tailwind-cli.andrich.me/ (DNS failure). Try https://django-tailwind-cli.readthedocs.io/ during setup.

Sources for the superseded section 6a:
- [django-tailwind docs] https://django-tailwind.readthedocs.io/en/latest/ (installation, settings, standalone-vs-npm)
- [PyPI] https://pypi.org/project/django-tailwind/
- [changelog] https://github.com/timonweb/django-tailwind/blob/master/CHANGELOG.md
- [daisyUI install] https://daisyui.com/docs/install/ and https://daisyui.com/docs/install/django/
