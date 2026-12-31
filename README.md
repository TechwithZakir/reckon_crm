# Reckon CRM

Reckon CRM is Frappe CRM's leads, deals, organizations and contacts, with **Field Visits** for field sales, on the
standard Frappe **Desk** with the Reckon Aura theme, the same way every other Reckon module works. Each company sees only
its own CRM records.

**Version 0.4.0 (unreleased).** Reckon CRM no longer uses Frappe CRM's separate Vue screen at `/crm`. Every `/crm`
address redirects to the matching Desk page. See the [release notes](RELEASE_NOTES.md) for what was tested and what
was not. Update them with every change set.

## Where things are

Open the **Reckon CRM** tile: it lands on the **CRM Dashboard** at `/desk/reckon-crm/reckon-crm-dashboard` (KPIs, leads
and deals, open deals by stage, field visits, calls and tasks, in the Accounts Dashboard style; it counts only what the
person may open). The workspace home is `/desk/reckon-crm`. The Reckon CRM sidebar has:

- Home (the Reckon CRM workspace), Leads, Deals, Organizations, Contacts, Tasks, Notes, Call Logs
- **Field Sales:** Field Visits, Visit Calendar, Visit Map, Customer Locations
- **Settings:** Reckon CRM Settings (Administrator), CRM Settings, Lead and Deal Statuses, Lost Reasons

| Old address | Desk page |
| --- | --- |
| `/crm`, `/crm/dashboard` | `/desk/reckon-crm/reckon-crm-dashboard` |
| `/crm/leads`, `/crm/leads/view/...` | `/desk/reckon-crm/crm-lead` |
| `/crm/leads/<name>` | `/desk/reckon-crm/crm-lead/<name>` |
| `/crm/deals...`, `/crm/organizations...`, `/crm/contacts...` | the same, for `crm-deal`, `crm-organization`, `contact` |
| `/crm/notes`, `/crm/tasks`, `/crm/call-logs` | `fcrm-note`, `crm-task`, `crm-call-log` lists |
| `/crm/visits` | `/desk/reckon-crm/crm-field-visit` |
| `/crm/visit-settings` | `/desk/reckon-crm/reckon-crm-settings` |
| anything else under `/crm/` | `/desk/reckon-crm/reckon-crm-dashboard` |

The rules are in `reckon_crm/redirects.py` (Frappe `website_redirects`, HTTP 302, query string kept). The Frappe CRM tile
stays hidden by the SaaS platform; the Frappe CRM app stays installed because Reckon CRM is built on it.

## Field Visits on Desk

- **CRM Lead, Deal and Organization forms:** a Field Visits section (latest five visits, each with Check in / Check out /
  Open), a **Field Visits** button group (Schedule visit, View visits, Add customer location) and the Connections tab
  (Field Sales: visits and customer locations). Lead and Deal forms also have **Sales Agent > Copilot**.
- **Schedule visit:** a dialog for the record, visit type, date, start and end time, customer location and purpose.
  Sales Managers can assign up to 25 people (one visit each, all or none saved). Others schedule for themselves.
- **CRM Field Visit form:** status, verification, distance, check-in and check-out times and duration above the fields, and
  a map with the customer location, its radius, and where check-in and check-out happened. Buttons: **Check in** /
  **Check out** (browser GPS, read only when pressed), the same without location, Check distance, Add to calendar,
  Cancel visit. Check-out asks for the outcome, a meeting summary, products of interest (CRM Product or Item, interest
  level, note), other notes and the next follow-up date, which creates a CRM Task or a planned visit.
- **CRM Customer Location form:** a map with the check-in radius. Tap the map or use **Use my current location** to set
  the point. **Schedule visit here** opens the schedule dialog with that location.
- **Field Visits list:** status colours, **Schedule visit**, **My visits today** and **Calendar** (one entry per visit on
  its planned date).

Everything is decided on the server, as before: `reckon_crm.api.visits` and `reckon_crm.api.geo` check permissions, the
geofence, who may check in (only the assigned person), and status changes. A completed, cancelled or missed visit cannot
be changed. There is no background tracking, and a browser's location cannot prove presence. Maps use OpenStreetMap
tiles through Frappe's Leaflet bundle.

## Follow-ups, reminders and results

- **Reminders** (`services/reminders.py`, every 15 minutes): due and overdue CRM Tasks and planned visits, in the bell, on
  phones through Aura, and by email. Each item is reminded once per date for "due" and once for "overdue". Items due
  before **Reminders from** in Reckon CRM Settings are never announced. Switch off with **Send reminders**.
- **Missed** (daily): a planned visit of an earlier day, planned on or after **Reminders from**, becomes Missed.
- **CRM Dashboard**: results per salesperson and per territory, filters for both, and the records behind each number.
- **Visit Map** (`/desk/reckon-crm/reckon-crm-visit-map`): check-ins of one day per salesperson, from the points saved at check-in.

Everyone sees only what they may open: a salesperson their own visits, a Sales Manager the visits of the Company.

The Desk code is plain JavaScript in `reckon_crm/public`:

- `public/js/reckon_crm_desk.js`: shared helpers (`window.reckon_crm`), loaded on every Desk page through
  `reckon_crm_desk.bundle.js` (Frappe builds it into a content-hashed file, so browsers never keep an old copy)
- `public/js/crm_reference_visits.js`: the Lead, Deal and Organization form additions
- `reckon_crm/doctype/crm_field_visit/crm_field_visit{,_list,_calendar}.js`, `crm_customer_location/crm_customer_location.js`
- `public/css/reckon_crm_desk.bundle.css`
- `reckon_crm/sidebar/reckon_crm/reckon_crm.json` (the Desk sidebar) and `reckon_crm/workspace/reckon_crm/reckon_crm.json`

## Access

Nothing about data, permissions or company scoping changed. CRM-only tenants (the platform's Desk guard) may now also open
CRM Field Visit, CRM Customer Location and the Reckon CRM workspace on Desk; both DocTypes are scoped through the CRM
record they belong to (`has_permission` and `permission_query_conditions` in `hooks.py`).

## Install or update on a Bench

```sh
bench get-app https://github.com/TechwithZakir/reckon_crm.git
bench --site YOUR_SITE install-app reckon_crm   # or: migrate, on an update
bench build --app reckon_crm
bench --site YOUR_SITE clear-cache
bench --site YOUR_SITE execute reckon_crm.diagnostics.status
```

`bench build --app reckon_crm` builds the two Desk bundles (no Vue, no CRM source needed). On a site that ran 0.3.x, the old
build output (`reckon_crm/public/frontend/`, `reckon_crm/templates/reckon_crm.*`) is no longer used and may be deleted.

## Development and checks

```sh
npm ci && npm test                                  # Desk script helpers (node --test)
python -m unittest discover -s tests/backend -v     # redirects, hooks, sidebar, visit rules (Frappe mocked)
python -m unittest discover -s tests/saas -v
```

The tests mock Frappe. The tenant scoping audit workflow installs the app on a real Frappe 16 site, migrates it and runs
`reckon_crm.site_checks.run` (two companies, salespeople, a manager). It creates test records: never run it on a live site.
Browser checks are recorded in the release notes.

## License

GPL-3.0-or-later. Frappe CRM retains its upstream copyright and license notices. No upstream source is vendored here.
