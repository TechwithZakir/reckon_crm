# Reckon CRM release notes

All implemented features, changes, and fixes are recorded here. Unreleased work
is not a published release. Preserve previous entries when adding new versions.

## Unreleased

### Visit report, follow-ups, reminders, team results and visit map

#### Added

- **Visit report at check-out.** Check out now also asks for a meeting summary and the products of interest: CRM Products
  or Items the person may open, each with an interest level (High, Medium, Low) and a note. The report is shown on the
  visit, in the visit history of the lead, deal and organization, and in the timeline comment. New child DocType
  `CRM Visit Product`. A completed visit stays final: the report cannot be changed afterwards.
- **The next follow-up becomes real work.** A follow-up date at check-out creates a CRM Task (default) or a planned visit for
  the same person on the same record. The visit links to it. If it cannot be created, the check-out is not saved either.
- **Reminders** for open CRM Tasks and planned visits, in the bell (so Aura also sends them to phones) and by one email per
  person per run. Job every 15 minutes:

  | Item | Due | Overdue |
  | --- | --- | --- |
  | Task without a time | 08:00 on the day | 08:00 the next day |
  | Task with a time | 1 hour before, at the latest 17:00 | 08:00 the next day |
  | Visit without a time | 08:00 on the day | 17:00 if nobody checked in |
  | Visit with a time | 1 hour before | planned end (or 1 hour after the start) if nobody checked in |

  Each item is reminded once for "due" and once for "overdue" per date (`CRM Reminder Log`, unique key). A new date gives
  new reminders. After an outage, reminders more than 7 days old are dropped.
- **Missed visits.** A daily job marks a planned visit of an earlier day Missed. A missed visit has **Schedule again**.
- **CRM Dashboard: Results by Salesperson and Results by Territory** (leads, deals, won deals, won value, visits done and
  planned, calls, overdue tasks), filters for both, and a list of the records behind each number (up to 200).
- **Visit Map** page (`reckon-crm-visit-map`, also in the sidebar and quick actions): check-ins of one day per salesperson,
  numbered in order. It uses only the points saved at check-in and check-out; there is no live or background tracking.
- Settings: **Send reminders** (on by default) and the read-only **Reminders from**.
- Tests: `tests/backend/test_visit_report.py`, more Desk tests, and `reckon_crm/site_checks.py`, which CI runs on a real
  Frappe 16 site with two companies, salespeople and a Sales Manager. It creates test records: never run it on a live site.

#### Fixed

- **Visits with a synced task could not be saved.** With "Sync tasks" on, check-in, check-out, cancel and Missed failed with
  "Integration links are managed by the visit", because the task's number was compared with its text. No migration needed.
- **Visits and customer locations were refused to everyone except Administrator on Frappe 16.** The app's permission check
  returned nothing for "no objection"; Frappe 16 reads that as a refusal (Frappe 15 did not). It now returns yes, and the
  role permissions decide as before: a salesperson opens only their own visits, a Sales Manager those of the Company. No
  role or permission record changes. Found by the new checks on a real Frappe 16 site.

#### Changed

- `patches.txt` now has the pre and post model sync sections. The two old patches stay in the first.

#### Migration

- Run `bench --site SITE migrate`, `bench build --app reckon_crm`, clear the cache and restart the workers and scheduler.
- **Nothing old is touched or announced.** The patch `start_reminders` saves the time of the update in **Reminders from**.
  Tasks and visits that were due before it get no reminder, and visits planned before that day keep their status.
- No role, permission, user or existing record is changed. The new DocTypes add their own permission rows only.

#### Limits

- On a new install (not an update) the app's first patches are marked done without running, so the Company field on leads,
  deals and organizations is missing. Older problem, not fixed here; run `reckon_crm.patches.crm_company_scope.execute` once.
- A Company admin without the **Sales Manager** role is not a manager for visits, so the dashboard and the map show that
  person's own visits only. This is the existing rule.
- Reminders need the scheduler to run; emails also need an outgoing email account.
- Checked on a real Frappe 16 site in CI: report, follow-ups, reminders sent once, Missed, results, map and Company limits, as
  salespeople and a Sales Manager of two companies.
- Checked in a browser with test data in place of a server (desktop and phone width): dashboard tables, filters and lists, the
  map, and the check-out form. Not yet checked on a real Desk.

### 0.4.0: Reckon CRM on the standard Desk

#### Changed

- Reckon CRM runs on the standard Frappe Desk with the Reckon Aura theme, like every other module. The Reckon CRM tile,
  `app_icon_route` and the SaaS landing route open the CRM Dashboard, `/desk/reckon-crm/reckon-crm-dashboard`.
- Every `/crm` address redirects (HTTP 302, query kept) to the matching Desk page: lists, a lead, deal, organization or
  contact by name, the visits page and visit settings. Rules in `reckon_crm/redirects.py`.
- New Desk sidebar "Reckon CRM": Home, Leads, Deals, Organizations, Contacts, Tasks, Notes, Call Logs, Field Sales
  (Field Visits, Visit Calendar, Customer Locations) and Settings. New workspace "Reckon CRM" with shortcuts.
- CRM-only tenants may open CRM Field Visit, CRM Customer Location and the Reckon CRM workspace on Desk (platform Desk
  guard). Both DocTypes were already scoped through their CRM record; no permission rule changed.

#### Added

- **CRM Dashboard** Desk page (`reckon-crm-dashboard`), in the Accounts Dashboard style: KPIs with change against the previous
  period (new leads, new deals, open pipeline, won value, win rate, field visits, calls, open tasks); leads vs deals,
  visits and calls by month; lead status and sources, open deals by stage, visit status, check-in verification, calls
  by type; top sales people, quick actions, upcoming visits, overdue tasks, recent leads and calls. Data from
  `reckon_crm.api.dashboard.dashboard_data`, read only through `frappe.get_list`, so company and team rules apply;
  calls count only when linked to a lead or deal the person can open (a call log has no company of its own).
- Field Visits on Desk, replacing the Vue screens: Check in / Check out with browser GPS on the CRM Field Visit form (and
  without location), Check distance, Add to calendar, Cancel visit, a Leaflet map with the customer location, radius and
  check-in/out points; a map and "Use my current location" on CRM Customer Location; a Field Visits section, button
  group and Connections entry on CRM Lead, Deal and Organization; a Schedule visit dialog (up to 25 assignees for
  managers); Field Visits list colours, My visits today, and a calendar view.
- The Sales Agent copilot is a **Sales Agent > Copilot** button on Desk Lead and Deal forms.
- Tests: `tests/desk/desk.test.mjs` (Desk helpers and wiring) and `tests/backend/test_desk_redirects.py` (redirects, tile,
  sidebar, workspace, Desk guard lists, Connections).

#### Removed

- The Vue extension of Frappe CRM (`frontend/`, `scripts/`, the `page_renderer`, `api/theme.py`) and its build and
  upstream-source CI job. Git history keeps it. `bench build --app reckon_crm` now only builds the two small Desk bundles.

#### Notes

- No DocType, field, permission or company-scoping change. Server rules for visits are unchanged.
- Migrate after pulling (new Sidebar and Workspace records). The old build output on a server is unused and may be deleted.
- Browser checks on erpdev (Chrome, desktop and 390px phone width): `/crm/leads/view/list` and `/crm/leads/<name>` redirect
  to the Desk list and lead; the lead shows the Field Visits section, button groups and Connections; Schedule visit made a
  visit and its calendar event; Check in with GPS saved the visit as Started and, with desktop accuracy of about 100 km,
  correctly unverified ("Accuracy Too Low"); Check out with outcome and notes completed it, and the form shows the
  facts, map and check-in/out points. Fixed during the check: the Visits section landed in a hidden dashboard area, the
  browser kept a stale unversioned script (now hashed bundles), and a visit without a customer location drew a point
  at 0,0.
- Also in 0.4.0: leads and deals open on standard Kanban boards "Leads by Status" and "Deals by Status" (default view
  Kanban, set after migrate); the Lead, Deal and Organization forms show Details, Person and Others on one Details page,
  with the automatic first tab (Visits section, Connections) renamed "Visits" and moved last. The dashboard page is
  `reckon-crm-dashboard`, because `crm-dashboard` is the Desk route of Frappe CRM's own CRM Dashboard DocType.
- Deployed 2026-12-24 to erpdev, distribution.reckon.tech and erp.reckon.tech (backups before each step) and checked in
  the browser on erpdev: dashboard with live figures, both Kanban boards, the single Details page.
- erpdev, distribution.reckon.tech and erp.reckon.tech share one bench. RDBL (reckonerp.rdblbd.com) was deployed on
  2026-12-24 at 047d99e after the owner's go-ahead, from 0.3.0 (89ce03a), with a database and config backup first; web
  and workers restarted; `/crm` opens the CRM Dashboard there with live figures.
- A Sidebar or Workspace change reaches a site only when its file's `modified` is newer; 047d99e bumped both after the
  dashboard rename, and a test now checks it.
- Lead form, 7adf893 to b148140: the lead's Details tab is one simple form in three two-column cards: Lead (status,
  source, owner, Lead Company), Person (name, email, phones, gender, job title) and Company (website, industry,
  territory, size, revenue, social links, logo, description). Sections left empty are hidden.
- Lead Company is the lead's organization. The workspace's own Company is hidden on the lead form (the server fills it).
- Lead and Deal get **Tasks**, **Notes** and **Call Logs** tabs, real Frappe tabs listing the records linked to that lead
  or deal (read with the person's own permissions, count on the tab), with **New task**, **Add note** and **Log a call**.
  Log a call saves a Manual call log (their number and your number, since both ends must be phone numbers; result,
  time, minutes) and, if text is given, a linked note after the call. Tab order: Details, Tasks, Notes, Call Logs,
  Visits, then Products, SLA, Log, Syncing.
- Newer Frappe CRM (RDBL, 16.x) starts the lead with its own Person tab, so Frappe makes no automatic first tab; the
  script then makes a "Visits" tab itself (b148140). Deployed 2026-12-24 to the shared bench and RDBL (backups first;
  RDBL builds need `nvm use 24`) and checked on app.reckon.tech and RDBL. On erpdev a test task, call and note were
  added to CRM-LEAD-2026-00052.

### Lost Reason on Create Lead

#### Fixed

- Create Lead no longer fails with "Please specify a reason for losing the lead" with no field to answer it: the Lost
  Reason (and its notes for "Other") now appear in the form once a Lost status such as Unqualified or Junk is chosen, and
  the reason is required then. Applied on migrate to the "CRM Lead-Quick Entry" layout; unchanged once in place.
- Not verified in the browser yet.

### Ask Aura AI in the CRM, own app icon

#### Changed

- The CRM's Ask AI is now the Desk's Ask Aura AI panel: same markup, classes, chat with history, voice, "Dock to right"
  and Ctrl/Cmd+J, answered by `reckon_aura_theme.api.ask`. It replaces the earlier one-line command box.
- The Aura tools (Ask Aura AI, density, accent, light/dark) float at the bottom right, in the same place and with the same
  CSS as on the Desk. CRM keeps its own Collapse button; the Desk gets a matching Collapse / Expand row from the Aura theme.
- `aura-desk-ui.css` is generated from the Desk stylesheet by `scripts/sync-aura-css.mjs` so both look the same. The sidebar
  tools are the same floating dock as the Desk's, so Ask Aura AI sits in the same place everywhere.
- Reckon CRM has its own Desk apps-screen icon (`public/images/reckon-crm.svg`).

#### Notes

- The platform hides the Frappe CRM and Frappe HR tiles from the Desk apps screen once Reckon CRM and Reckon HRMS are
  installed. The apps stay installed: Reckon CRM is built on CRM.
- Rebuild the frontend (`npm run build`) after pulling this change.

### Lead and deal tab scrolling

#### Fixed

- Backend contract tests write the exact adapter target files the renderer validates,
  so the CI `unit` job passes after the target list was narrowed.

- The Leads and Deals tab strips scroll sideways with a visible horizontal
  scrollbar, matching the Desk's Employee form. The upstream CRM hid the bar
  with a zero-height rule; the Reckon theme overrides it for `[role="tablist"]`.
- Choosing a tab keeps the strip's scroll position. Frappe CRM re-creates the tab strip
  on each tab change, which reset a scrolled strip to its first tab. The theme now
  restores the saved position on the new strip (`frontend/src/extensions/theme/tabStrip.js`).

#### Validation and limitations

- Frontend build and the frontend test suite are run before release. Visual
  check in the browser on Windows Chrome is pending.

### CRM-native visit interface

#### Changed

- Replaced the custom Visit workspace controls with the Frappe UI components
  used by Frappe CRM: `Button`, `FormControl`, `ListView`, `Checkbox`, and
  `MultiSelect`.
- Visit schedules now use Frappe CRM form controls for record selection, date
  and time, visit type, customer location, purpose, and calendar-related
  actions. The visit list now uses the native CRM list layout.
- Replaced the custom assigned-user checkbox/search panel with Frappe UI’s
  searchable multi-select. It retains the server-filtered eligible-user list
  and the independent-visit-per-user behavior.
- Replaced the custom settings checkboxes and visit detail action buttons with
  native Frappe UI controls, preserving the separately configurable Calendar,
  Task, and HRMS sync behavior.

#### Validation and limitations

- The 10 frontend component and adapter tests and the production build against
  the inspected CRM develop frontend passed locally. Live Frappe 15, 16, and
  latest verification remains pending.

### Visit Settings access

#### Changed

- Moved Visit Settings from the Visits workspace to the standalone
  `/crm/visit-settings` page. Field Visits shows its link only for Administrator.
- Restricted settings API and Desk DocType access to the `Administrator` account.
  Direct navigation by any other user receives a permission error.
- Retained independent checkbox switches for Calendar, CRM Tasks, HRMS Employee
  Checkin, and auto-attendance. Each can be enabled or disabled separately.

#### Validation

- Added an Administrator-only settings permission test. Frontend compilation and
  the production build are pending rerun for this page move.

### Field visit integrations and interactive maps (0.3.0)

#### Added

- System Manager-controlled **Visit settings** in the Visits workspace for native
  Calendar, CRM Task, and optional HRMS Employee Checkin sync. Calendar defaults
  on; Task and HRMS sync default off. Settings change future saves only.
- Manager multi-user selector that searches enabled, CRM-role users who can read
  the selected CRM record. Scheduling creates an independently attributable visit
  per selected user, up to 25, rather than sharing one check-in/out record.
- One-way CRM Task synchronization when enabled, including assignee, linked CRM
  record, planned timing, status, and protected task link. Native Task assignment
  behavior continues to run.
- Optional Employee Checkin IN/OUT synchronization on actual visit transitions.
  It resolves the assigned user’s single active Employee, persists server-captured
  coordinates when available, and lets native HRMS geofence, shift, duplicate, and
  attendance validation run. The setting can skip auto-attendance by default.
- An interactive Leaflet/OpenStreetMap map with native-looking controls: zoom/pan,
  click-to-select customer location, radius circle, Fetch geolocation, retryable
  tile error, and saved/captured visit markers.

#### Changed

- Reworked visit styling to use Frappe CRM surface, ink, outline, spacing, and
  button tokens instead of custom green controls.
- Calendar, Task, and HRMS integrations are server-side, settings-gated, and use
  server-owned links. A failure aborts the triggering visit action; no integration
  is silently reported as complete.
- HRMS sync now uses the server-only lifecycle direction marked at check-in or
  check-out, rather than relying on framework-specific previous-document timing.
- Version is 0.3.0. Migration now creates Reckon CRM Settings and adds Task and
  HRMS-link fields to CRM Field Visit.

#### Fixed

- Replaced the static map iframe with the requested interactive map experience.
- Removed the duplicate location-fetch action; Fetch geolocation is now part of
  the interactive map, where its resulting marker is immediately visible.
- Fixed Bench production builds by resolving Leaflet from the installed CRM
  frontend, which already declares it, rather than requiring a separate Reckon
  app `node_modules` installation.
- Location failure messages now explain denied permission, timeout, and device
  service failure. The browser owns the permission prompt; the user can retry
  Fetch geolocation after granting access.

#### Validation and limitations

- 41 local Python tests, 10 frontend tests, and a production build against
  inspected CRM develop passed. Tests cover disabled settings, multi-assignment
  de-duplication and limits, sync routing, HRMS requirement/user/employee checks,
  integration failure propagation, and coordinate handling.
- Live Bench migration, Frappe 15/16/latest runtime behavior, Calendar/Task
  permissions, actual browser permission prompts, HRMS Employee Checkin creation,
  map tiles, CSP, and transactions remain pending verification.
- Interactive maps use OpenStreetMap tiles and send tile requests/coordinates to
  that provider; internet access and CSP `img-src` access to tile.openstreetmap.org
  are required. There is no offline map or continuous tracking.
- HRMS is not imported by common modules. Enabling its setting requires HRMS and
  a migrated Employee Checkin schema; it does not create attendance records itself.
- If the CRM frontend's Leaflet package is absent, `bench build` now stops with
  the direct remediation: run `yarn install` in `apps/crm`, then rebuild.
- Integration-managed Event and CRM Task records cannot be edited or deleted
  directly; update the visit. Disabling an integration pauses future updates and
  preserves existing linked records.

### Visit action visibility

#### Fixed

- Visit rows now explicitly show Open visit / Check in, Check out, or View details,
  according to status and the current assignee. Started visits show Check out.
- Opening a visit closes scheduling, scrolls to the details and moves keyboard
  focus there. Added loading feedback and guarded against stale detail responses
  when switching CRM records or opening another visit.
- Display saved check-in and check-out coordinate maps in visit details and explain
  when the current user is not the assignee. Location errors now distinguish denied
  permission, timeout and unavailable positioning, with browser-permission guidance.

#### Validation

- 10 frontend tests and the production build passed locally. Live site behavior
  and real device permission prompts remain pending verification.

### Visit scheduling improvements (0.2.1)

#### Added

- OpenStreetMap previews in the new customer location form and for the saved
  location selected when scheduling a visit. Maps update with valid coordinates,
  include a marker, zoom controls, and a larger-map link; invalid/empty coordinates
  show guidance. This is a preview, not a map-based coordinate picker.
- Automatic one-way sync from saved visits to private native Frappe Events.
  The scheduling user owns the Event and the assignee is a participant. Schedule,
  purpose, assignee, completion, and cancellation changes reuse the linked Event.
- Date-only visits become all-day Events; timed visits without an end reserve
  one hour. Deleting a planned visit cancels its Event.
- A Sync to calendar action for older active visits without an Event, plus an
  Open calendar link using CRM Calendar when available and Desk Calendar otherwise.
- Unit coverage for calendar date ranges, reuse, permissions, protected links,
  incompatible schemas, failed creation, and map coordinate bounds. Expanded the
  disposable-site integration tests for Event creation, rescheduling and cancellation.

#### Changed

- Package version is 0.2.1. Added a protected Calendar Event link and migration
  diagnostics for that column. Event sync and visit saves use the same transaction.
- Calendar Events derived from visits must be edited through their visit; direct
  Event edits/deletes are rejected. Ordinary native Events remain editable.
- Updated the deployment guide with map hosting requirements, calendar behavior,
  prerequisites, and live acceptance checks.

#### Fixed

- Aligned Status, All statuses, and Refresh on one horizontal row.
- Reject an end time without a start time, avoiding ambiguous calendar ranges.
- Avoid putting the special Administrator user ID into native Email fields.

#### Validation and deployment

- 32 local Python tests and 10 frontend tests passed. Production build against
  inspected CRM develop passed. Browser inspection confirmed filter alignment
  and a loaded map marker using synthetic coordinates, without live CRM writes.
- Frappe Event schemas inspected on version-15, version-16 and develop; runtime
  checks reject missing required fields. Live version compatibility, migration,
  assignment visibility and calendar transactions remain unverified.
- After deploying the code, migrate the correct Bench site, rebuild Reckon CRM,
  clear cache, and restart workers. Frappe CRM must already be installed. Users
  scheduling visits need native Event creation permission; missing permission or
  Event failures roll back the visit save rather than silently skipping sync.
- Map previews require internet access to OpenStreetMap and send coordinates
  to that provider; no API key or new dependency is needed. A restrictive CSP must
  permit frames from https://www.openstreetmap.org. There is no offline map.
- Existing visits are not bulk-modified: active visits sync on their next save
  or through Sync to calendar. Google/Outlook sync is not enabled. Native CRM
  notification settings continue to apply; this change adds no notification jobs.
- Administrator's own Events use ownership, not an email participant. When another
  user assigns a visit to Administrator, use the creator's calendar filter to see
  that Event; ordinary email-based assignees appear in their own calendar.

### Phase 1 — Field Visit engine (0.2.0)

#### Added

- CRM Field Visit and CRM Customer Location DocTypes using native CRM Lead,
  CRM Deal, and CRM Organization references, with CRM sales-role permissions.
- Scheduling, manager assignment, visit list/history, detail controls, customer
  location creation, and status filtering in `/crm/visits` and Lead/Deal tabs.
- Server-owned check-in/check-out timestamps, actors, duration, coordinate and
  accuracy capture, customer-coordinate/radius snapshots, and Haversine distance.
- Server geo preview and explicit unverified check-in/out when GPS is unavailable.
  Outside-radius and accuracy-over-100m samples are flagged rather than blocked.
- Completion outcome, notes, follow-up date, private photo/file upload, and a
  native CRM timeline completion comment in the same transaction. The native
  Desk form includes an optional Signature field; SPA signature capture is deferred.
- Assigned-user and native CRM reference permission enforcement for APIs and Desk
  lists, immutable closed visits, and parameter-safe list permission conditions.
- Unit tests for geofences, lifecycle, actor/reference permissions, direct audit
  mutation, and list restrictions, plus a disposable-site integration test.
- Migration readiness diagnostics and the Phase 1 deployment/acceptance guide.

#### Changed

- Replaced Phase 0 empty placeholders with the visit workspace and forms.
- Advanced Python/frontend package versions to 0.2.0; unreleased work is not a
  published package or deployed-site certification.
- Recorded the user's explicit instruction to proceed with Phase 1 while retaining
  unverified Phase 0 site checks. ERPNext and HRMS remain optional and unused.
- Build metadata now records the extension version so deploying new server code
  cannot silently activate an old Reckon frontend bundle.

#### Fixed

- Direct JSON flags cannot authorize protected lifecycle changes: transitions use
  a server-only identity token, with row locks and state checks on mutation.
- Corrected mocked-module isolation so the expanded Python suite runs together.
- Reject public, external, and unrelated attachment links on direct DocType saves.
- Handle malformed metadata safely and report missing migrations and builds independently.
- Scope visit definition styles and box sizing to prevent layout overflow or changes to native CRM panels.

#### Validation and limitations

- 27 local Python tests and 9 frontend validation/compilation tests passed on
  2026-09-12. A full production build against inspected CRM develop passed.
- Both adapter compilation checks against the inspected CRM main/develop refs passed;
  this is not live certification of every Frappe 15/16/latest combination.
- Local browser smoke test with simulated records passed scheduling, check-in
  without GPS, completion, and the completed read-only presentation. This does
  not validate the deployed API or database.
- Live database tests, migrations, concurrent requests, mobile geolocation, file
  permissions, and native timeline behavior on the deployed site remain pending.
- Lists currently show the latest 100 accessible visits. Reference ID search
  returns 30 choices; large-site permission queries require load testing.
- No automatic missed visits, follow-up tasks, notifications, My Day/maps,
  HRMS/ERPNext integration, quotations, or AI are included in this phase.

### Live acceptance evidence

#### Changed

- Recorded the deployed screenshot confirming the desktop Field Sales sidebar
  and CRM Lead Visits empty state, plus the observed guest access denial.
- Kept the other live checks pending; the user authorized Phase 1 development.
  The screenshot does not certify Deal, mobile, PWA, or uninstall behavior.

### Installation troubleshooting — 2026-09-11

#### Added

- Administrator-only Bench diagnostic command, `reckon_crm.diagnostics.status`,
  reporting missing site prerequisites, renderer hooks, frontend assets, invalid
  metadata, disabled configuration, and stale CRM source fingerprints.
- Installation output now explicitly reports whether Reckon's frontend is ready
  and gives the build command when it is inactive.
- Troubleshooting instructions explain the build/cache checks and that Phase 0
  appears inside `/crm`, without a separate Desk workspace.

#### Fixed

- Frontend activation failures now have diagnostic reasons instead of only a
  boolean fallback result. The original CRM fallback is preserved.
- Disabled sites receive the enable command instead of an unnecessary rebuild
  instruction; missing hook lists and empty build IDs are handled safely.

#### Validation

- All 10 Python adapter tests passed, including four new tests for diagnostic
  outcomes, stale/missing assets, and installation messages.
- `git diff --check` passed. No frontend changes required a new frontend build.

#### Limitations

- The reported installed-site issue is not yet reproduced: its Frappe/CRM versions
  and build output are needed to identify the actual cause. These local changes
  have not been deployed to that site.

### Phase 0 — extension proof of concept

Recorded on 2026-09-11. Current package version: `0.1.0`.
Implementation and local validation are complete for the items below; live
Bench acceptance remains pending.

### Added

- Frappe app scaffold for `reckon_crm`, package metadata, module declaration,
  installation hooks, and GPL-3.0-or-later license.
- Frappe CRM prerequisite enforcement through `required_apps = ["crm"]` and
  an installation check. Frappe CRM must already be installed on the target site.
- Installation guard requiring Frappe 15 or newer. ERPNext and HRMS remain optional.
- Internal extension registries for CRM tabs, routes, sidebar items, and actions,
  with input validation, duplicate detection, and registration disposal.
- `/crm/visits` and the `FIELD SALES → Field Visits` sidebar entry.
- Visits tabs for native CRM Lead and CRM Deal on desktop and mobile, showing
  “No visits found. Schedule your first visit.” Scheduling is not yet implemented.
- Responsive empty-state components and visit icon.
- Vite adapter that extends the installed CRM source in memory without changing
  upstream files. Desktop/mobile integration and build coupling are isolated
  inside the adapter layer.
- Compatibility preflight, source fingerprints, and rejection of incompatible
  source anchors or an existing upstream `/visits` route.
- Narrow website renderer that reuses CRM's access checks, redirects, and boot
  data. Authenticated HTML uses `Cache-Control: no-store, private`.
- Fallback to the original CRM renderer when Reckon is disabled, assets or
  metadata are missing, or the checked CRM source fingerprints no longer match.
- `reckon_crm_disabled` site configuration flag and website-cache clearing hooks
  for installation, migration, and uninstall.
- Separate build directories that retain previous assets during rebuilds, with
  generated boot templates and compatibility metadata.
- Reckon PWA manifest and static-asset caching. No authenticated HTML or API
  response caching, offline record editing, or background GPS tracking.
- Frontend registry and adapter tests, actual upstream Vue compilation tests,
  Python installation/renderer contract tests, and GitHub Actions checks.
- Installation, architecture, disable/uninstall, compatibility, and acceptance
  documentation, plus a preserved copy of the supplied phased project plan.
- This separate release notes file, linked from the README, and a persistent
  repository rule requiring updates for every feature, change, and fix.

### Changed

- Build dependency resolution uses the installed CRM frontend's toolchain so
  Reckon can compile with its host's Vue, Vite, and Frappe UI versions.
- Build activation checks for CRM boot data and Reckon asset paths before
  publishing the generated template.
- Compatibility reporting distinguishes the Frappe 15/16/latest target from
  verified source/build checks and still-pending site acceptance.

### Fixed

- Import-only package exports now resolve through the host package loader,
  fixing the Frappe UI Vite plugin loading failure.
- Tailwind configuration uses Tailwind's loader, fixing extensionless plugin
  imports during production builds.
- Route validation rejects malformed paths, including protocol-relative paths,
  and detects conflicting registry names and paths.
- Disposing an old registration cannot remove a newer entry with the same key.
- Adapter test fixtures now use a valid Vue tab-slot parent for compilation.

### Validation

- 17 automated checks passed: 9 frontend tests, 2 upstream source compilation
  tests, and 6 Python contract tests.
- Stable CRM production frontend build passed with Vite 5.4.21 and PWA 0.21.2
  at CRM revision `52c500d6bdac3cd51553f95cfae9c7a940d99f1a`.
- Latest inspected CRM production frontend build passed with Vite 8.2.0 and
  PWA 1.3.0 at revision `73a209823730adb8d1f3e64ac471971f63362ca2`.
- Confirmed the renderer hook exists in the inspected Frappe 15, 16, and
  development sources. This is source verification, not site certification.
- Python wheel packaging passed.
- Compared 1,903 original CRM source files across the two build snapshots;
  none were changed.
- Local builds used Windows and Node 24.14.1, with current development Frappe
  shared UI source. Stable builds emitted upstream chunk-size and missing
  GitHub brand-icon fallback warnings without failing.

### Prerequisites and limitations

- Install a compatible Frappe CRM version on the site before Reckon CRM, and
  install that CRM version's frontend dependencies before building Reckon.
- Rebuild Reckon after upgrading CRM; unexpected source layouts require an
  adapter update. Historic and future CRM versions are not universally certified.
- Live Bench installation, authentication, browser navigation, mobile/PWA, and
  uninstall checks remain pending. See the [acceptance checklist](docs/phase-0-acceptance.md).
- No visit DocTypes, scheduling, geofences, quotations, business integrations,
  or AI features have been implemented. These belong to later phases.
- Action registration exists, but action rendering is deferred to Phase 1.
- No database migration is introduced in Phase 0. The repository has not been
  published or installed on a live site.
