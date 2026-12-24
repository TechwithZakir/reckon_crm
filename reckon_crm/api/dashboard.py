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


@frappe.whitelist(methods=["GET", "POST"])
def dashboard_data(from_date=None, to_date=None):
    logged_in()
    end = getdate(to_date or nowdate())
    start = getdate(from_date or get_first_day(add_months(end, -5)))
    if start > end:
        frappe.throw("From Date must be on or before To Date.")
    if (end - start).days > 3 * 366:
        frappe.throw("Choose a period of at most three years.")
    prev_start, prev_end = previous_period(start, end)
    today = getdate(nowdate())
    deal_types = _status_types("CRM Deal Status")
    lead_types = _status_types("CRM Lead Status")
    currency = frappe.db.get_default("currency") or "BDT"

    leads = _rows("CRM Lead", ["name", "lead_name", "organization", "status", "source", "lead_owner", "creation"],
                  {"creation": _in(prev_start, f"{end} 23:59:59")})
    lead_now = [r for r in leads if getdate(r.creation) >= start]
    lead_before = [r for r in leads if getdate(r.creation) < start]

    deals = _rows("CRM Deal", ["name", "organization", "status", "deal_value", "expected_deal_value", "probability",
                               "deal_owner", "creation", "closed_date", "expected_closure_date", "modified"])
    def closed_on(row):
        return getdate(row.closed_date or row.modified)
    def value(row):
        return flt(row.deal_value or row.expected_deal_value)
    deal_now = [r for r in deals if start <= getdate(r.creation) <= end]
    deal_before = [r for r in deals if prev_start <= getdate(r.creation) <= prev_end]
    open_deals = [r for r in deals if deal_types.get(r.status) not in ("Won", "Lost")]
    won_now = [r for r in deals if deal_types.get(r.status) == "Won" and start <= closed_on(r) <= end]
    won_before = [r for r in deals if deal_types.get(r.status) == "Won" and prev_start <= closed_on(r) <= prev_end]
    lost_now = [r for r in deals if deal_types.get(r.status) == "Lost" and start <= closed_on(r) <= end]

    visits = _rows("CRM Field Visit", ["name", "reference_doctype", "reference_name", "planned_date", "planned_start_time",
                                       "status", "assigned_to", "geo_status", "visit_purpose"],
                   {"planned_date": _in(prev_start, max(end, today + timedelta(days=14)))})
    visit_now = [r for r in visits if start <= getdate(r.planned_date) <= end]
    visit_before = [r for r in visits if prev_start <= getdate(r.planned_date) <= prev_end]
    upcoming = sorted((r for r in visits if r.status == "Planned" and getdate(r.planned_date) >= today),
                      key=lambda r: (str(r.planned_date), str(r.planned_start_time or "")))[:RECENT]

    # Calls: only those on a lead or deal this person can open (a call log has no company of its own).
    readable = {("CRM Lead", r.name) for r in _rows("CRM Lead", ["name"])} | {("CRM Deal", r.name) for r in deals}
    calls = [r for r in _rows("CRM Call Log", ["name", "type", "status", "duration", "reference_doctype",
                                               "reference_docname", "creation", "caller", "receiver"],
                              {"creation": _in(prev_start, f"{end} 23:59:59"),
                               "reference_doctype": ["in", ["CRM Lead", "CRM Deal"]]}, order_by="creation desc")
             if (r.reference_doctype, r.reference_docname) in readable]
    call_now = [r for r in calls if getdate(r.creation) >= start]
    call_before = [r for r in calls if getdate(r.creation) < start]

    tasks = _rows("CRM Task", ["name", "title", "status", "due_date", "assigned_to", "priority", "reference_doctype",
                               "reference_docname"], {"status": ["not in", ["Done", "Canceled"]]})
    overdue = sorted((r for r in tasks if r.due_date and getdate(r.due_date) < today), key=lambda r: str(r.due_date))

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

    reps: dict[str, dict] = {}
    for row in won_now:
        rep = reps.setdefault(row.deal_owner or "", {"won_value": 0.0, "won": 0, "visits": 0})
        rep["won_value"] += value(row)
        rep["won"] += 1
    for row in visit_now:
        if row.status == "Completed":
            reps.setdefault(row.assigned_to or "", {"won_value": 0.0, "won": 0, "visits": 0})["visits"] += 1
    reps.pop("", None)
    names = _user_names(list(reps) + [r.lead_owner for r in lead_now] + [r.assigned_to for r in upcoming + overdue]
                        + [r.caller for r in call_now] + [r.receiver for r in call_now])
    top_reps = sorted(({"user": user, "name": names.get(user, user), **data} for user, data in reps.items()),
                      key=lambda r: (-r["won_value"], -r["visits"]))[:6]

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
