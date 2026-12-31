"""Company separation for Frappe CRM's own endpoints (``override_whitelisted_methods`` in hooks.py).

These upstream functions read every Company's rows directly, so the normal permission rules never run. Upstream has one
company per site; here many share it. Staff of the platform keep the original behaviour. For everyone else:

- the old dashboard charts are refused: the Reckon CRM Dashboard replaces them and follows the permission rules;
- people and organizations are limited to the caller's own Company;
- a lookup about one record first needs the right to open that record.
"""

from __future__ import annotations

import frappe


def _companies() -> list[str] | None:
    """The caller's Companies, or None for no limit: staff of the platform, or a site without the SaaS platform."""
    if "reckon_saas_platform" not in frappe.get_installed_apps():
        return None  # a single-company site: there are no tenants to separate
    from reckon_saas_platform.tenant_security import get_user_companies, user_can_bypass_tenant

    return None if user_can_bypass_tenant(frappe.session.user) else get_user_companies(frappe.session.user)


def _colleagues(companies: list[str]) -> set[str]:
    """People of these Companies, and always the caller."""
    users = frappe.get_all("Tenant User Assignment", filters={"company": ["in", companies], "active": 1},
                           pluck="user") if companies else []
    return {frappe.session.user, *users}


def _refuse_charts() -> None:
    if _companies() is not None:
        frappe.throw("Use the CRM Dashboard in Reckon CRM for these figures.", frappe.PermissionError)


@frappe.whitelist()
def get_dashboard(from_date: str | None = None, to_date: str | None = None, user: str | None = None):
    _refuse_charts()
    from crm.api.dashboard import get_dashboard as original

    return original(from_date=from_date, to_date=to_date, user=user)


@frappe.whitelist()
def get_chart(name: str, type: str, from_date: str | None = None, to_date: str | None = None, user: str | None = None):
    _refuse_charts()
    from crm.api.dashboard import get_chart as original

    return original(name=name, type=type, from_date=from_date, to_date=to_date, user=user)


@frappe.whitelist()
def get_users(include_all: bool | str = False):
    from crm.api.session import get_users as original

    users, crm_users = original(include_all=include_all)
    companies = _companies()
    if companies is None:
        return users, crm_users
    allowed = _colleagues(companies)
    return [u for u in users if u["name"] in allowed], [u for u in crm_users if u["name"] in allowed]


@frappe.whitelist()
def get_user_info(users: str | list):
    from crm.api.session import get_user_info as original

    rows = original(users=users)
    companies = _companies()
    if companies is None:
        return rows
    allowed = _colleagues(companies)
    return [row for row in rows if row["name"] in allowed]


@frappe.whitelist()
def get_organizations():
    from crm.api.session import get_organizations as original

    rows = original()
    companies = _companies()
    return rows if companies is None else [row for row in rows if row.get("company") in companies]


@frappe.whitelist()
def get_linked_docs_of_document(doctype: str, docname: str):
    frappe.has_permission(doctype, "read", docname, throw=True)
    from crm.api.doc import get_linked_docs_of_document as original

    return original(doctype=doctype, docname=docname)


@frappe.whitelist()
def get_assigned_users(doctype: str, name: str | int, default_assigned_to: str | None = None):
    frappe.has_permission(doctype, "read", name, throw=True)
    from crm.api.doc import get_assigned_users as original

    return original(doctype=doctype, name=name, default_assigned_to=default_assigned_to)


@frappe.whitelist()
def get_assignment_rules_list():
    if not frappe.has_permission("Assignment Rule", "read"):
        return []
    from crm.api.assignment_rule import get_assignment_rules_list as original

    return original()
