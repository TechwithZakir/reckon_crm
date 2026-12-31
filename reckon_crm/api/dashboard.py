"""CRM Dashboard data (Desk page ``reckon-crm-dashboard``). Read-only.

Every read goes through ``frappe.get_list``, so each person sees only what the normal permission rules give them:
leads, deals and organizations of their own company, their own or their team's visits and tasks. CRM Call Log has no
company of its own, so only calls linked to a lead or deal the person can open are counted.
"""

from __future__ import annotations

from datetime import date, timedelta

import frappe
from frappe.utils import add_months, flt, get_first_day, getdate, nowdate

from reckon_crm.utils.permissions import logged_in

MAX_MONTHS = 12
RECENT = 8
MAX_DETAILS = 200
NOT_SET = "__none__"  # the filter value for "nobody" or "no territory"
REFERENCES = ("CRM Lead", "CRM Deal", "CRM Organization")
GEO_STATES = ("Within Radius", "Outside Radius", "Accuracy Too Low", "Location Unavailable", "Not Checked")


# ---- Pure helpers (unit-tested without a site) ----

def previous_period(start: date, end: date) -> tuple[date, date]:
    """The same number of days just before ``start``."""
    days = (end - start).days + 1
    return start - timedelta(days=days), start - timedelta(days=1)


def change(current: float, previous: float) -> float | None:
    """Percent change, or None when there was nothing before (shown as "New")."""
    if not previous:
        return None if current else 0.0
    return round((current - previous) / abs(previous) * 100, 1)


def month_buckets(start: date, end: date) -> list[tuple[str, date, date]]:
    """(label, first day, last day) per month in the range, at most the last ``MAX_MONTHS``."""
    months = []
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        nxt = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
        months.append((cursor.strftime("%b %y"), max(cursor, start), min(nxt - timedelta(days=1), end)))
        cursor = nxt
    return months[-MAX_MONTHS:]


def bucket_counts(dates, buckets) -> list[int]:
    counts = [0] * len(buckets)
    for value in dates:
        if not value:
            continue
        value = value.date() if hasattr(value, "date") and callable(value.date) else value
        for index, (_label, first, last) in enumerate(buckets):
            if first <= value <= last:
                counts[index] += 1
                break
    return counts


def win_rate(won: int, lost: int) -> float:
    return round(won / (won + lost) * 100, 1) if won + lost else 0.0


def tally(rows, key, order=None) -> list[dict]:
    counts: dict[str, int] = {}
    for row in rows:
        label = row.get(key) or "Not set"
        counts[label] = counts.get(label, 0) + 1
    labels = [label for label in (order or []) if label in counts] + sorted(
        (label for label in counts if label not in (order or [])), key=lambda label: -counts[label])
    return [{"label": label, "count": counts[label]} for label in labels]


def matches(row, salesperson=None, territory=None) -> bool:
    """Does a tagged row (``person``, ``area``) belong to the chosen salesperson and territory?"""
    for wanted, value in ((salesperson, row.get("person")), (territory, row.get("area"))):
        if wanted and (value or NOT_SET) != wanted:
            return False
    return True


MEASURES = ("leads", "deals", "won", "visits", "visits_completed", "calls", "overdue_tasks")


def performance(groups: dict, key: str, value) -> list[dict]:
    """One line per salesperson (``key="person"``) or territory (``key="area"``), best first, "not set" last.

    ``groups`` holds the tagged rows per measure; ``value`` reads a deal's amount.
    """
    lines: dict[str, dict] = {}

    def line(row):
        name = row.get(key) or NOT_SET
        return lines.setdefault(name, {"key": name, **dict.fromkeys(MEASURES, 0), "won_value": 0.0})

    for measure, rows in groups.items():
        for row in rows:
            line(row)[measure] += 1
            if measure == "won":
                line(row)["won_value"] += value(row)
            elif measure == "visits" and row.get("status") == "Completed":
                line(row)["visits_completed"] += 1
    return sorted(lines.values(), key=lambda x: (x["key"] == NOT_SET, -x["won_value"], -x["won"], -x["deals"], -x["leads"],
                                                 -x["visits"], x["key"]))


def options(rows, key, labels=None) -> list[dict]:
    """The filter's choices: only people and territories found on records this person can open."""
    values = {row.get(key) for row in rows}
    found = [{"value": v, "label": (labels or {}).get(v, v)} for v in values if v]
    found.sort(key=lambda o: str(o["label"]).lower())
    return found + ([{"value": NOT_SET, "label": "Not set"}] if None in values or "" in values else [])


# ---- Site reads ----

def _rows(doctype, fields, filters=None, order_by=None, limit=0):
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    return frappe.get_list(doctype, fields=fields, filters=filters or {}, order_by=order_by, limit_page_length=limit)


def _status_types(doctype):
    if not frappe.db.exists("DocType", doctype):
        return {}
    return {row.name: row.type for row in frappe.get_all(doctype, fields=["name", "type"])}


def _in(start, end):
    return ["between", [str(start), str(end)]]


def _user_names(users):
    users = [u for u in set(users) if u]
    if not users:
        return {}
    return {row.name: row.full_name or row.name for row in frappe.get_all(
        "User", filters={"name": ["in", users]}, fields=["name", "full_name"])}


def deal_value(row):
    return flt(row.deal_value or row.expected_deal_value)


def closed_on(row):
    return getdate(row.closed_date or row.modified)


def _period(from_date, to_date):
    end = getdate(to_date or nowdate())
    start = getdate(from_date or get_first_day(add_months(end, -5)))
    if start > end:
        frappe.throw("From Date must be on or before To Date.")
    if (end - start).days > 3 * 366:
        frappe.throw("Choose a period of at most three years.")
    return start, end


def _load(start, end, salesperson=None, territory=None):
    """Every record the dashboard counts, tagged with its salesperson and territory, then narrowed to the filters.

    Visits, calls and tasks have no territory of their own: they take the one on their lead, deal or organization.
    """
    prev_start, prev_end = previous_period(start, end)
    today = getdate(nowdate())
    deal_types = _status_types("CRM Deal Status")
    lead_filter = {"creation": _in(prev_start, f"{end} 23:59:59")}

    all_leads = _rows("CRM Lead", ["name", "territory", "lead_owner"])
    leads = _rows("CRM Lead", ["name", "lead_name", "organization", "status", "source", "lead_owner", "territory",
                               "creation"], lead_filter)
    deals = _rows("CRM Deal", ["name", "organization", "status", "deal_value", "expected_deal_value", "probability",
                               "deal_owner", "territory", "creation", "closed_date", "expected_closure_date", "modified"])
    organizations = _rows("CRM Organization", ["name", "territory"])
    areas = {(doctype, row.name): row.territory for doctype, rows in zip(REFERENCES, (all_leads, deals, organizations))
             for row in rows}

    visits = _rows("CRM Field Visit", ["name", "reference_doctype", "reference_name", "planned_date", "planned_start_time",
                                       "status", "assigned_to", "geo_status", "visit_purpose", "outcome"],
                   {"planned_date": _in(prev_start, max(end, today + timedelta(days=14)))})
    # Calls: only those on a lead or deal this person can open (a call log has no company of its own).
    readable = {key for key in areas if key[0] != "CRM Organization"}
    calls = [r for r in _rows("CRM Call Log", ["name", "type", "status", "duration", "reference_doctype",
                                               "reference_docname", "creation", "caller", "receiver"],
                              {"creation": _in(prev_start, f"{end} 23:59:59"),
                               "reference_doctype": ["in", ["CRM Lead", "CRM Deal"]]}, order_by="creation desc")
             if (r.reference_doctype, r.reference_docname) in readable]
    tasks = _rows("CRM Task", ["name", "title", "status", "due_date", "assigned_to", "priority", "reference_doctype",
                               "reference_docname"], {"status": ["not in", ["Done", "Canceled"]]})

    for rows, owner in ((all_leads, "lead_owner"), (leads, "lead_owner"), (deals, "deal_owner")):
        for row in rows:
            row.person, row.area = row.get(owner), row.territory
    for row in visits:
        row.person, row.area = row.assigned_to, areas.get((row.reference_doctype, row.reference_name))
    for row in calls:
        row.person, row.area = row.caller or row.receiver, areas.get((row.reference_doctype, row.reference_docname))
    for row in tasks:
        row.person, row.area = row.assigned_to, areas.get((row.reference_doctype, row.reference_docname))

    everything = [*all_leads, *deals, *visits, *calls, *tasks]
    leads, deals, visits, calls, tasks = ([r for r in rows if matches(r, salesperson, territory)]
                                          for rows in (leads, deals, visits, calls, tasks))
    return frappe._dict(
        everything=everything, leads=leads, deals=deals, visits=visits, calls=calls, tasks=tasks, deal_types=deal_types,
        prev_start=prev_start, prev_end=prev_end, today=today,
        lead_now=[r for r in leads if getdate(r.creation) >= start],
        deal_now=[r for r in deals if start <= getdate(r.creation) <= end],
        won_now=[r for r in deals if deal_types.get(r.status) == "Won" and start <= closed_on(r) <= end],
        visit_now=[r for r in visits if start <= getdate(r.planned_date) <= end],
        call_now=[r for r in calls if getdate(r.creation) >= start],
        overdue=sorted((r for r in tasks if r.due_date and getdate(r.due_date) < today), key=lambda r: str(r.due_date)),
    )


@frappe.whitelist(methods=["GET", "POST"])
def dashboard_data(from_date=None, to_date=None, salesperson=None, territory=None):
    logged_in()
    start, end = _period(from_date, to_date)
    d = _load(start, end, salesperson, territory)
    prev_start, prev_end, today, deal_types = d.prev_start, d.prev_end, d.today, d.deal_types
    lead_types = _status_types("CRM Lead Status")
    currency = frappe.db.get_default("currency") or "BDT"
    value = deal_value

    lead_now, deal_now, won_now, visit_now, call_now = d.lead_now, d.deal_now, d.won_now, d.visit_now, d.call_now
    deals, tasks, overdue = d.deals, d.tasks, d.overdue
    lead_before = [r for r in d.leads if getdate(r.creation) < start]
    deal_before = [r for r in deals if prev_start <= getdate(r.creation) <= prev_end]
    open_deals = [r for r in deals if deal_types.get(r.status) not in ("Won", "Lost")]
    won_before = [r for r in deals if deal_types.get(r.status) == "Won" and prev_start <= closed_on(r) <= prev_end]
    lost_now = [r for r in deals if deal_types.get(r.status) == "Lost" and start <= closed_on(r) <= end]
    visit_before = [r for r in d.visits if prev_start <= getdate(r.planned_date) <= prev_end]
    upcoming = sorted((r for r in d.visits if r.status == "Planned" and getdate(r.planned_date) >= today),
                      key=lambda r: (str(r.planned_date), str(r.planned_start_time or "")))[:RECENT]
    call_before = [r for r in d.calls if getdate(r.creation) < start]

    buckets = month_buckets(start, end)
    labels = [label for label, _f, _l in buckets]
    lead_counts = bucket_counts([r.creation for r in lead_now], buckets)
    deal_counts = bucket_counts([r.creation for r in deal_now], buckets)
    won_counts = bucket_counts([closed_on(r) for r in won_now], buckets)
    planned_counts = bucket_counts([getdate(r.planned_date) for r in visit_now], buckets)
    done_counts = bucket_counts([getdate(r.planned_date) for r in visit_now if r.status == "Completed"], buckets)
    call_counts = bucket_counts([r.creation for r in call_now], buckets)

    pipeline = []
    for status in sorted({r.status for r in open_deals if r.status}, key=lambda s: list(deal_types).index(s) if s in deal_types else 99):
        rows = [r for r in open_deals if r.status == status]
        pipeline.append({"status": status, "type": deal_types.get(status), "count": len(rows),
                         "value": sum(value(r) for r in rows)})

    groups = {"leads": lead_now, "deals": deal_now, "won": won_now, "visits": visit_now, "calls": call_now,
              "overdue_tasks": overdue}
    names = _user_names([r.person for r in d.everything] + [r.receiver for r in call_now])
    by_person = [{**row, "label": "Not set" if row["key"] == NOT_SET else names.get(row["key"], row["key"])}
                 for row in performance(groups, "person", value)]
    by_territory = [{**row, "label": "Not set" if row["key"] == NOT_SET else row["key"]}
                    for row in performance(groups, "area", value)]
    top_reps = [{"user": r["key"], "name": r["label"], "won_value": r["won_value"], "won": r["won"],
                 "visits": r["visits_completed"]}
                for r in by_person if r["key"] != NOT_SET and (r["won"] or r["visits_completed"])]
    top_reps = sorted(top_reps, key=lambda r: (-r["won_value"], -r["visits"]))[:6]

    kpis = {
        "leads": len(lead_now), "deals": len(deal_now), "pipeline": sum(value(r) for r in open_deals),
        "open_deals": len(open_deals), "won_value": sum(value(r) for r in won_now), "won": len(won_now),
        "win_rate": win_rate(len(won_now), len(lost_now)), "visits": len(visit_now),
        "visits_completed": sum(r.status == "Completed" for r in visit_now), "calls": len(call_now),
        "open_tasks": len(tasks), "overdue_tasks": len(overdue),
        "converted": sum(lead_types.get(r.status) == "Won" for r in lead_now),
    }
    return {
        "currency": currency,
        "period": {"from_date": str(start), "to_date": str(end)},
        "previous_period": {"from_date": str(prev_start), "to_date": str(prev_end)},
        "kpis": kpis,
        "comparison": {
            "leads": change(len(lead_now), len(lead_before)), "deals": change(len(deal_now), len(deal_before)),
            "won_value": change(kpis["won_value"], sum(value(r) for r in won_before)),
            "visits": change(len(visit_now), len(visit_before)), "calls": change(len(call_now), len(call_before)),
        },
        "trend": [{"label": label, "leads": a, "deals": b, "won": c}
                  for label, a, b, c in zip(labels, lead_counts, deal_counts, won_counts)],
        "visit_trend": [{"label": label, "planned": a, "completed": b} for label, a, b in zip(labels, planned_counts, done_counts)],
        "call_trend": [{"label": label, "calls": a} for label, a in zip(labels, call_counts)],
        "lead_status": [{**row, "type": lead_types.get(row["label"])} for row in tally(lead_now, "status", list(lead_types))],
        "lead_sources": tally(lead_now, "source")[:6],
        "pipeline": pipeline,
        "visit_status": tally(visit_now, "status", ["Planned", "Started", "Completed", "Cancelled", "Missed"]),
        "geo": tally([r for r in visit_now if r.status in ("Started", "Completed")], "geo_status", list(GEO_STATES)),
        "call_types": tally(call_now, "type", ["Outgoing", "Incoming"]),
        "call_status": tally(call_now, "status")[:6],
        "top_reps": top_reps,
        "by_salesperson": by_person,
        "by_territory": by_territory,
        "filters": {"salesperson": salesperson or "", "territory": territory or "",
                    "salespersons": options(d.everything, "person", names), "territories": options(d.everything, "area")},
        "recent_leads": [{"name": r.name, "title": r.lead_name or r.organization or r.name, "organization": r.organization,
                          "status": r.status, "source": r.source, "owner": names.get(r.lead_owner, r.lead_owner),
                          "created": str(getdate(r.creation))}
                         for r in sorted(lead_now, key=lambda r: str(r.creation), reverse=True)[:RECENT]],
        "upcoming_visits": [{"name": r.name, "reference_doctype": r.reference_doctype, "reference_name": r.reference_name,
                             "date": str(r.planned_date), "time": str(r.planned_start_time or "")[:5],
                             "purpose": r.visit_purpose, "assigned_to": names.get(r.assigned_to, r.assigned_to)}
                            for r in upcoming],
        "recent_calls": [{"name": r.name, "type": r.type, "status": r.status, "duration": r.duration,
                          "reference_doctype": r.reference_doctype, "reference_name": r.reference_docname,
                          "when": str(r.creation)[:16], "by": names.get(r.caller or r.receiver, r.caller or r.receiver)}
                         for r in call_now[:RECENT]],
        "overdue_tasks": [{"name": r.name, "title": r.title, "due": str(r.due_date)[:10], "priority": r.priority,
                           "assigned_to": names.get(r.assigned_to, r.assigned_to),
                           "reference_doctype": r.reference_doctype, "reference_name": r.reference_docname}
                          for r in overdue[:RECENT]],
    }


def _detail(doctype, row, title, date, status=None, amount=None):
    return {"doctype": doctype, "name": str(row.name), "title": title or str(row.name), "date": str(date or "")[:10],
            "status": status, "amount": amount, "person": row.person, "territory": row.area}


DETAILS = {
    "leads": ("lead_now", lambda r: _detail("CRM Lead", r, r.lead_name or r.organization, getdate(r.creation), r.status)),
    "deals": ("deal_now", lambda r: _detail("CRM Deal", r, r.organization, getdate(r.creation), r.status, deal_value(r))),
    "won": ("won_now", lambda r: _detail("CRM Deal", r, r.organization, closed_on(r), r.status, deal_value(r))),
    "visits": ("visit_now", lambda r: _detail("CRM Field Visit", r, r.outcome or r.visit_purpose, r.planned_date, r.status)),
    "calls": ("call_now", lambda r: _detail("CRM Call Log", r, f"{r.type or 'Call'}: {r.reference_docname}", r.creation, r.status)),
    "overdue_tasks": ("overdue", lambda r: _detail("CRM Task", r, r.title, r.due_date, r.status)),
}


@frappe.whitelist(methods=["GET", "POST"])
def dashboard_details(measure, from_date=None, to_date=None, salesperson=None, territory=None):
    """The records behind one number of the salesperson or territory table (same reads, so the counts agree)."""
    logged_in()
    if measure not in DETAILS:
        frappe.throw("Unknown figure.")
    start, end = _period(from_date, to_date)
    source, shape = DETAILS[measure]
    rows = _load(start, end, salesperson, territory)[source]
    shown = [shape(row) for row in rows[:MAX_DETAILS]]
    names = _user_names([row["person"] for row in shown])
    for row in shown:
        row["person"] = names.get(row["person"], row["person"])
    return {"measure": measure, "total": len(rows), "rows": shown}
