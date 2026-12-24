"""Desk entry points for Reckon CRM."""

from __future__ import annotations

import frappe

from reckon_crm.saas_constants import ADMIN_ROLE, ROLES, USER_ROLE


def can_see_app() -> bool:
    """The Reckon CRM tile shows for Administrators and for users with a CRM role."""
    user = frappe.session.user
    if user == "Guest":
        return False
    if user == "Administrator":
        return True
    roles = set(frappe.get_roles(user))
    return bool(roles & (set(ROLES) | {ADMIN_ROLE, USER_ROLE})) or any(
        role.startswith("Reckon CRM ") and " - " in role for role in roles
    )


def reference_dashboard(data=None, doctype="CRM Lead"):
    """Connections tab on CRM Lead, Deal and Organization: their Field Visits and Customer Locations.

    Both point back through ``reference_doctype`` + ``reference_name`` (a Dynamic Link). Counts and lists go
    through ``frappe.get_list``, so the visit and location permission rules decide what is counted.
    """
    data = frappe._dict(data or {})
    data.setdefault("fieldname", "reference_name")
    data["non_standard_fieldnames"] = {
        **(data.get("non_standard_fieldnames") or {}),
        "CRM Field Visit": "reference_name",
        "CRM Customer Location": "reference_name",
    }
    transactions = [t for t in (data.get("transactions") or []) if t.get("label") != "Field Sales"]
    transactions.append({"label": "Field Sales", "items": ["CRM Field Visit", "CRM Customer Location"]})
    data["transactions"] = transactions
    # Narrow the counts to this record type too, as a Deal and an Organization could share a name.
    data["dynamic_links"] = {**(data.get("dynamic_links") or {}), "reference_name": [doctype, "reference_doctype"]}
    return data


def lead_dashboard(data=None):
    return reference_dashboard(data, "CRM Lead")


def deal_dashboard(data=None):
    return reference_dashboard(data, "CRM Deal")


def organization_dashboard(data=None):
    return reference_dashboard(data, "CRM Organization")
