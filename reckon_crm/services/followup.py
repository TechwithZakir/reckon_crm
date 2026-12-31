"""The next follow-up of a completed visit: one CRM Task or one planned visit for the same person."""

from datetime import datetime, time

import frappe
from frappe.utils import getdate

FOLLOWUP_TYPES = ("CRM Task", "CRM Field Visit")
TASK_HOUR = time(17, 0)


def task_due(day, has_all_day):
    """An all-day task keeps only its day. Older Frappe CRM has no all-day tasks, so the end of the working day is used."""
    return datetime.combine(getdate(day), time.min if has_all_day else TASK_HOUR)


def create(visit, title):
    """Runs in the check-out's own transaction: if the follow-up cannot be made, the visit is not completed either."""
    kind = visit.followup_type
    if kind == "CRM Field Visit":
        doc = frappe.get_doc({
            "doctype": kind, "status": "Planned", "reference_doctype": visit.reference_doctype,
            "reference_name": visit.reference_name, "visit_type": "Follow-up",
            "visit_purpose": f"Follow up: {visit.outcome}", "planned_date": visit.next_followup_date,
            "assigned_to": visit.assigned_to, "customer_location": visit.customer_location,
        }).insert()
    else:
        if not frappe.has_permission("CRM Task", "create"):
            frappe.throw("You cannot create tasks. Choose a planned visit as the follow-up.", frappe.PermissionError)
        task = frappe.new_doc("CRM Task")
        all_day = task.meta.has_field("all_day")
        task.update({
            "title": f"Follow up: {title}"[:140], "description": frappe.utils.escape_html(visit.outcome),
            "assigned_to": visit.assigned_to, "due_date": task_due(visit.next_followup_date, all_day),
            "reference_doctype": visit.reference_doctype, "reference_docname": visit.reference_name,
            "status": "Todo", "priority": "Medium",
        })
        if all_day:
            task.all_day = 1
        # The person may create tasks and read this record (both checked). Newer Frappe CRM also asks for the lead's
        # owner, which is narrower than Reckon CRM's Company rule, so its own check is skipped here.
        doc = task.insert(ignore_permissions=True)
    visit.db_set("followup_name", str(doc.name), update_modified=False)
    return doc
