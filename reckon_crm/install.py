"""Install without provisioning ERPNext, HRMS, or modifying CRM records."""

import frappe


def check_dependencies():
    if "crm" not in frappe.get_installed_apps():
        frappe.throw("Install Frappe CRM before installing Reckon CRM.")
    major = int(frappe.__version__.split(".")[0])
    if major < 15:
        frappe.throw("Reckon CRM requires Frappe 15 or newer.")


def clear_website_cache():
    from frappe.website.utils import clear_cache

    clear_cache()


LOST_FIELDS = ("lost_reason", "lost_notes")
LOST_SECTION = "reckon_lost_section"


def with_lost_reason(layout: list) -> list:
    """The Create Lead quick-entry layout plus a Lost Reason section (unchanged when it already has one)."""
    if any(field in LOST_FIELDS for tab in layout for column in tab.get("columns", []) for field in column.get("fields", [])):
        return layout
    return [*layout, {"name": LOST_SECTION, "columns": [
        {"name": f"{LOST_SECTION}_a", "fields": ["lost_reason"]},
        {"name": f"{LOST_SECTION}_b", "fields": ["lost_notes"]},
    ]}]


def show_lost_reason_on_create_lead():
    """Create Lead can pick a Lost status (Unqualified, Junk), which needs a reason, so ask for it there.

    The two fields only appear once the chosen status is of type Lost, and the reason is then required.
    Runs after migrate; changes nothing once it is in place.
    """
    import json

    if not frappe.db.exists("DocType", "CRM Fields Layout") or not frappe.db.exists("DocType", "CRM Lost Reason"):
        return
    name = "CRM Lead-Quick Entry"
    if frappe.db.exists("CRM Fields Layout", name):
        layout = json.loads(frappe.db.get_value("CRM Fields Layout", name, "layout") or "[]")
        new = with_lost_reason(layout)
        if new != layout:
            frappe.db.set_value("CRM Fields Layout", name, "layout", json.dumps(new))
    lost = [row.name for row in frappe.get_all("CRM Lead Status", filters={"type": "Lost"}, fields=["name"])]
    if not lost:
        return
    shown = "eval:" + " || ".join(f"doc.status=={json.dumps(status)}" for status in lost)
    for field, prop, value in (("lost_reason", "depends_on", shown), ("lost_reason", "mandatory_depends_on", shown),
                               ("lost_notes", "depends_on", "eval:doc.lost_reason=='Other'")):
        frappe.make_property_setter({"doctype": "CRM Lead", "fieldname": field, "property": prop, "value": value,
                                     "property_type": "Data"}, validate_fields_for_doctype=False)
    frappe.clear_cache(doctype="CRM Lead")


KANBAN_DEFAULT = ("CRM Lead", "CRM Deal")


def open_leads_and_deals_on_kanban():
    """Leads and deals open on their status board ("Leads by Status", "Deals by Status", shipped as standard Kanban
    Boards). Frappe opens the person's last board, or the first one, when a DocType's default view is Kanban.
    The list and other views stay one click away in the view switcher."""
    for doctype in KANBAN_DEFAULT:
        if frappe.db.exists("DocType", doctype):
            frappe.make_property_setter({"doctype": doctype, "doctype_or_field": "DocType", "property": "default_view",
                                         "value": "Kanban", "property_type": "Select"}, validate_fields_for_doctype=False)
            frappe.clear_cache(doctype=doctype)


def after_install():
    clear_website_cache()
    print("Reckon CRM installed. Open /desk/reckon-crm (Field Visits: /desk/reckon-crm/crm-field-visit).")
