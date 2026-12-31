"""Products a visitor may pick as "products of interest": ERPNext Items and Frappe CRM Products.

Neither list may show another Company's rows. Items are scoped by the app that owns them (ReckonBooks adds the row
filter), so a tenant sees Items only where such a filter is installed. CRM Product has no Company, so a tenant sees
only the ones made by people of the same Company, the same rule as tasks and notes.
"""

import frappe

PRODUCT_TYPES = ("Item", "CRM Product")
INTEREST_LEVELS = ("High", "Medium", "Low")
TITLES = {"Item": "item_name", "CRM Product": "product_name"}
MAX_PRODUCTS = 30
MAX_NOTE = 500


def scope_filters(doctype, user=None):
    """List filters that keep ``doctype`` inside the user's Company, or None when the user may see no rows."""
    from reckon_saas_platform.tenant_security import tenant_company_or_none, user_can_bypass_tenant

    user = user or frappe.session.user
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read", user=user):
        return None
    if user_can_bypass_tenant(user):
        return []
    company = tenant_company_or_none(user)
    if not company:
        return None
    if doctype == "Item":
        return [] if (frappe.get_hooks("permission_query_conditions") or {}).get("Item") else None
    people = frappe.get_all("Tenant User Assignment", filters={"company": company, "active": 1}, pluck="user")
    return [["owner", "in", people]] if people else None


def _rows(doctype, filters, limit, or_filters=None):
    scope = scope_filters(doctype)
    if scope is None:
        return []
    return frappe.get_list(doctype, fields=["name", TITLES[doctype]], filters=[*scope, *filters], or_filters=or_filters,
                           order_by=f"{TITLES[doctype]} asc", limit_page_length=limit)


def search(text="", limit=20):
    if not isinstance(text, str) or len(text) > 100:
        frappe.throw("Search is too long.")
    found = []
    for doctype in PRODUCT_TYPES:
        filters = [["disabled", "=", 0]] + ([["has_variants", "=", 0]] if doctype == "Item" else [])
        like = ["like", f"%{text.strip()}%"]
        rows = _rows(doctype, filters, limit, [["name", *like], [TITLES[doctype], *like]] if text.strip() else None)
        found += [{"product_type": doctype, "product": row.name, "product_name": row.get(TITLES[doctype]) or row.name}
                  for row in rows]
    return found[:limit]


def clean(rows):
    """The products sent at check-out, checked: known type and level, readable by this person, no repeats."""
    rows = frappe.parse_json(rows) if isinstance(rows, str) else rows
    if not rows:
        return []
    if not isinstance(rows, list) or len(rows) > MAX_PRODUCTS or any(not isinstance(row, dict) for row in rows):
        frappe.throw(f"Choose at most {MAX_PRODUCTS} products.")
    result, seen = [], set()
    for row in rows:
        kind, product = row.get("product_type"), row.get("product")
        level, notes = row.get("interest_level") or "Medium", row.get("notes") or ""
        if kind not in PRODUCT_TYPES or not isinstance(product, str) or not product:
            frappe.throw("Choose each product from the list.")
        if level not in INTEREST_LEVELS:
            frappe.throw("Interest must be High, Medium or Low.")
        if not isinstance(notes, str) or len(notes) > MAX_NOTE:
            frappe.throw(f"Product notes must be at most {MAX_NOTE} characters.")
        if (kind, product) in seen:
            frappe.throw("Each product can be added only once.")
        seen.add((kind, product))
        found = _rows(kind, [["name", "=", product]], 1)
        if not found:
            frappe.throw("You cannot use this product.", frappe.PermissionError)
        result.append({"product_type": kind, "product": found[0].name, "interest_level": level, "notes": notes.strip(),
                       "product_name": found[0].get(TITLES[kind]) or found[0].name})
    return result
