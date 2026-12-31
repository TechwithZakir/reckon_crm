"""Where people checked in on one day (Desk page ``reckon-crm-visit-map``). Read-only.

Only the points saved when someone pressed Check in or Check out are shown; nobody is followed between visits. Reads go
through ``frappe.get_list``: a salesperson sees their own visits, a manager sees the team's, never another Company's.
"""

import frappe
from frappe.utils import getdate, nowdate

from reckon_crm.utils.permissions import logged_in

MAX_VISITS = 500
TITLES = {"CRM Lead": ("lead_name", "organization"), "CRM Deal": ("organization",), "CRM Organization": ("organization_name",)}


def point(latitude, longitude):
    """(lat, lon) or None. An empty Float reads as 0, and 0,0 is open sea, so it means "no location"."""
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None
    if (lat == 0 and lon == 0) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return {"lat": lat, "lon": lon}


def build(rows, titles, names, salesperson=None):
    """People of the day with their visits in check-in order. ``rows`` must be sorted by check-in time."""
    people: dict[str, dict] = {}
    for row in rows:
        person = people.setdefault(row["assigned_to"], {"user": row["assigned_to"], "visits": [],
                                                        "name": names.get(row["assigned_to"], row["assigned_to"])})
        person["visits"].append({
            "name": row["name"], "order": len(person["visits"]) + 1, "status": row["status"],
            "reference_doctype": row["reference_doctype"], "reference_name": row["reference_name"],
            "title": titles.get((row["reference_doctype"], row["reference_name"])) or row["reference_name"],
            "checkin_time": str(row["checkin_time"])[11:16], "checkout_time": str(row["checkout_time"] or "")[11:16],
            "geo_status": row["geo_status"], "outcome": row["outcome"],
            "checkin": point(row["checkin_latitude"], row["checkin_longitude"]),
            "checkout": point(row["checkout_latitude"], row["checkout_longitude"]) if row["checkout_time"] else None,
        })
    ordered = sorted(people.values(), key=lambda p: str(p["name"]).lower())
    choices = [{"value": p["user"], "label": p["name"]} for p in ordered]
    return {"salespersons": choices, "people": [p for p in ordered if not salesperson or p["user"] == salesperson]}


@frappe.whitelist(methods=["GET"])
def day_checkins(day=None, salesperson=None):
    logged_in()
    day = getdate(day or nowdate())
    rows = frappe.get_list("CRM Field Visit", fields=["name", "reference_doctype", "reference_name", "assigned_to", "status",
        "checkin_time", "checkout_time", "checkin_latitude", "checkin_longitude", "checkout_latitude", "checkout_longitude",
        "geo_status", "outcome"], filters={"checkin_time": ["between", [f"{day} 00:00:00", f"{day} 23:59:59.999999"]]},
        order_by="checkin_time asc", limit_page_length=MAX_VISITS)
    titles = {}
    for doctype, fields in TITLES.items():
        wanted = list({row.reference_name for row in rows if row.reference_doctype == doctype})
        if wanted:
            for ref in frappe.get_list(doctype, fields=["name", *fields], filters={"name": ["in", wanted]}, limit_page_length=0):
                titles[(doctype, ref.name)] = next((ref.get(f) for f in fields if ref.get(f)), ref.name)
    users = list({row.assigned_to for row in rows})
    names = {u.name: u.full_name or u.name for u in frappe.get_all("User", filters={"name": ["in", users]},
             fields=["name", "full_name"])} if users else {}
    return {"success": True, "message": None, "data": {"day": str(day), "limited": len(rows) == MAX_VISITS,
                                                       **build(rows, titles, names, salesperson)}}
