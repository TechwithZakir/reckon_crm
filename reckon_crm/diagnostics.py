"""Site diagnostics for `bench --site SITE execute reckon_crm.diagnostics.status`.

Intentionally not whitelisted: this is an administrator's Bench command, not a
public HTTP API. It does not write records or expose credentials.
"""

import os

import frappe

from reckon_crm.redirects import DESK_HOME, resolve

DESK_FILES = ("public/js/reckon_crm_desk.js", "public/css/reckon_crm_desk.bundle.css", "public/js/crm_reference_visits.js")


def status():
    apps = frappe.get_installed_apps()
    if "crm" not in apps:
        return {"ready": False, "reason": "Install Frappe CRM on this site first."}
    if "reckon_crm" not in apps:
        return {"ready": False, "reason": "Reckon CRM is not installed on this site."}
    result = {"url": DESK_HOME, "field_visits_url": f"{DESK_HOME}/crm-field-visit"}
    result["schema_ready"] = all(frappe.db.exists("DocType", name) for name in ("CRM Field Visit", "CRM Customer Location", "Reckon CRM Settings"))
    result["schema_ready"] = result["schema_ready"] and all(frappe.db.has_column("CRM Field Visit", field) for field in ("calendar_event", "crm_task", "employee_checkin", "employee_checkout"))
    result["desk_ready"] = bool(frappe.db.exists("Workspace", "Reckon CRM")) and all(
        os.path.isfile(frappe.get_app_path("reckon_crm", *name.split("/"))) for name in DESK_FILES)
    redirects = frappe.get_hooks("website_redirects") or []
    result["crm_redirect"] = resolve("/crm/leads", [r for r in redirects if isinstance(r, dict)])
    if not result["schema_ready"] or not result["desk_ready"]:
        result.update(ready=False, reason="Field visit DocTypes or the Reckon CRM workspace are missing. Migrate this site.",
                      migrate_command="bench --site YOUR_SITE migrate")
    elif result["crm_redirect"] != f"{DESK_HOME}/crm-lead":
        result.update(ready=False, reason="The /crm redirect is not active. Clear the cache and restart Bench.")
    else:
        result.update(ready=True, reason="Reckon CRM runs on Desk; /crm redirects there.")
    return result
